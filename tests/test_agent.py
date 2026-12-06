from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from faq_agent.api import create_app
from faq_agent.retriever import Retriever
from tests.fakes import ScriptedChatModel, tool_call


def test_retriever_finds_fees():
    hits = Retriever().search("trade cost free plan")
    assert hits and hits[0].source == "price_list.md"


def test_agent_uses_tool_then_answers():
    model = ScriptedChatModel(
        responses=[
            tool_call("search_docs", {"query": "trade fee"}),
            AIMessage("A trade costs EUR 0.99 (price_list.md)."),
        ]
    )
    client = TestClient(create_app(model, Retriever()))
    body = client.post("/chat", json={"message": "What does a trade cost?"}).json()
    assert "0.99" in body["answer"]
    # On the second call the model saw the tool result with the price list in it.
    assert "price_list.md" in model.calls[1][-1].content


def test_memory_across_requests():
    model = ScriptedChatModel(responses=[AIMessage("Hi Niklas!"), AIMessage("You're Niklas.")])
    client = TestClient(create_app(model, Retriever()))
    tid = client.post("/chat", json={"message": "I'm Niklas"}).json()["thread_id"]
    client.post("/chat", json={"message": "Who am I?", "thread_id": tid})
    assert len(model.calls[1]) == 4  # system prompt + 3 earlier/new messages


def test_health():
    client = TestClient(create_app(ScriptedChatModel(responses=[]), Retriever()))
    assert client.get("/health").json() == {"status": "ok"}


def test_build_model_reads_mistral_key(monkeypatch):
    from langchain_mistralai import ChatMistralAI

    from faq_agent.config import Settings
    from faq_agent.graph import build_model

    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    model = build_model(Settings(_env_file=None))
    assert isinstance(model, ChatMistralAI)
    assert model.mistral_api_key.get_secret_value() == "test-key"


def test_build_embeddings_needs_no_download(monkeypatch):
    # langchain-mistralai would otherwise fetch a tokenizer from Hugging Face at start-up.
    from faq_agent.config import Settings
    from faq_agent.graph import build_embeddings

    monkeypatch.setenv("LLM_API_KEY", "test-key")
    embeddings = build_embeddings(Settings(_env_file=None))
    assert embeddings.model == "mistral-embed"
    assert len(embeddings.tokenizer.encode("three short words").ids) == 3


def test_embeddings_can_be_switched_off(monkeypatch):
    from faq_agent.config import Settings
    from faq_agent.graph import build_embeddings

    monkeypatch.setenv("FAQ_USE_EMBEDDINGS", "false")
    assert build_embeddings(Settings(_env_file=None)) is None
