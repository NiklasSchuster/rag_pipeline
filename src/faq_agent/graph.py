"""The agent, as a LangGraph graph: a tool loop (ReAct) plus a checkpointer for memory.

    START ──▶ agent ──(model wants a tool)──▶ tools ──┐
                ▲  └──(model answered)──▶ END          │
                └─────────────────────────────────────┘

- agent: calls the LLM with the conversation. The LLM either answers, or asks to call a tool.
- tools: runs the requested tool(s) and adds the results to the conversation.
- The loop repeats until the LLM answers without asking for a tool.
- The checkpointer saves the conversation under a thread_id, so follow-up questions work.
"""

from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import SystemMessage
from langchain_core.tools import tool
from langchain_mistralai import ChatMistralAI, MistralAIEmbeddings
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from tokenizers import Tokenizer, models, pre_tokenizers

from faq_agent.config import Settings
from faq_agent.retriever import Retriever, load_chunks, load_local_docs, load_s3_docs

SYSTEM_PROMPT = """You are the FAQ assistant of DemoBroker, an online broker.
Answer questions about fees, products and the account using the search_docs tool.
Base your answer only on what the tool returns and name the source file.
If the documents don't cover a question, say so. Never give investment advice.
Answer in the user's language, briefly."""


def build_model(settings: Settings) -> BaseChatModel:
    if settings.api_key is None:
        raise RuntimeError("No API key: set MISTRAL_API_KEY or LLM_API_KEY in .env.")
    return ChatMistralAI(
        model=settings.model,
        api_key=settings.api_key,
        max_tokens=settings.max_tokens,
        temperature=settings.temperature,
        max_retries=2,
    )


def build_embeddings(settings: Settings) -> Embeddings | None:
    if not settings.use_embeddings:
        return None
    if settings.api_key is None:
        raise RuntimeError("No API key: set MISTRAL_API_KEY or LLM_API_KEY in .env.")
    return MistralAIEmbeddings(
        model=settings.embedding_model,
        api_key=settings.api_key,
        # Without this, langchain-mistralai downloads a tokenizer from Hugging Face at start-up
        # (only used to split large inputs into batches). A word-count tokenizer is enough here.
        tokenizer=_word_count_tokenizer(),
    )


def _word_count_tokenizer() -> Tokenizer:
    tokenizer = Tokenizer(models.WordLevel({"[UNK]": 0}, unk_token="[UNK]"))
    tokenizer.pre_tokenizer = pre_tokenizers.Whitespace()
    return tokenizer


def build_retriever(settings: Settings) -> Retriever:
    if settings.docs_bucket:
        docs = load_s3_docs(settings.docs_bucket, settings.docs_prefix)
    else:
        docs = load_local_docs()
    return Retriever(load_chunks(docs), build_embeddings(settings))


def build_graph(model: BaseChatModel, settings: Settings, retriever: Retriever):

    @tool
    def search_docs(query: str) -> str:
        """Search DemoBroker's documentation: price list, products and account FAQ."""
        hits = retriever.search(query, k=settings.top_k)
        if not hits:
            return "Nothing found."
        return "\n\n".join(f"[{h.source} / {h.heading}]\n{h.text}" for h in hits)

    tools = [search_docs]
    model_with_tools = model.bind_tools(tools)  # tells the model which tools exist

    def agent(state: MessagesState) -> dict:
        response = model_with_tools.invoke([SystemMessage(SYSTEM_PROMPT), *state["messages"]])
        return {"messages": [response]}  # appended to the list by the add_messages reducer

    builder = StateGraph(MessagesState)
    builder.add_node("agent", agent)
    builder.add_node("tools", ToolNode(tools))
    builder.add_edge(START, "agent")
    # tools_condition: go to "tools" if the last message has tool calls, otherwise to END
    builder.add_conditional_edges("agent", tools_condition)
    builder.add_edge("tools", "agent")
    return builder.compile(checkpointer=InMemorySaver())
