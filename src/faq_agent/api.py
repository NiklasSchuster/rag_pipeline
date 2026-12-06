"""HTTP API for the agent.

    POST /chat     {"message": "...", "thread_id": "optional"}
    GET  /health   used by the AWS load balancer to check the container is alive

Run locally:
    uv run uvicorn faq_agent.api:create_app --factory --reload
then open http://localhost:8000/docs
"""

import uuid

from fastapi import FastAPI
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from pydantic import BaseModel

from faq_agent.config import get_settings
from faq_agent.graph import build_graph, build_model, build_retriever
from faq_agent.retriever import Retriever


class ChatRequest(BaseModel):
    message: str
    thread_id: str | None = None


class ChatResponse(BaseModel):
    answer: str
    thread_id: str


def create_app(model: BaseChatModel | None = None, retriever: Retriever | None = None) -> FastAPI:
    """Tests pass a fake model and a keyword-only retriever, so they need no API key."""
    settings = get_settings()
    graph = build_graph(
        model or build_model(settings), settings, retriever or build_retriever(settings)
    )
    app = FastAPI(title="FAQ Agent")

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.post("/chat", response_model=ChatResponse)
    def chat(req: ChatRequest) -> ChatResponse:
        thread_id = req.thread_id or uuid.uuid4().hex
        result = graph.invoke(
            {"messages": [HumanMessage(req.message)]},
            config={"configurable": {"thread_id": thread_id}},
        )
        return ChatResponse(answer=result["messages"][-1].text, thread_id=thread_id)

    return app
