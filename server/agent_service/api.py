"""FastAPI service. The caller's role comes from the X-API-Key header (STAFF_API_KEY or MANAGER_API_KEY);
without a key the caller is a customer."""
from __future__ import annotations

import os

from fastapi import FastAPI, Header
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from .graph import SupportAgent
from .rbac import role_from_key

app = FastAPI(title="Summit Lark support agent (LangGraph)", version="0.1.0")
agent = SupportAgent(store=os.getenv("VECTOR_STORE", "faiss"))


class ChatIn(BaseModel):
    session_id: str = Field(min_length=1, max_length=64)
    message: str = Field(min_length=1, max_length=1000)


@app.get("/health")
def health():
    return {"ok": True, "vector_store": agent.retriever.store.name, "embedder": agent.retriever.embedder.name,
            "llm": getattr(agent.llm, "label", None) or "built-in rules"}


@app.post("/chat")
def chat(body: ChatIn, x_api_key: str | None = Header(default=None)):
    return agent.chat(body.session_id, body.message, role=role_from_key(x_api_key))


@app.get("/graph", response_class=PlainTextResponse)
def graph():
    return agent.mermaid()
