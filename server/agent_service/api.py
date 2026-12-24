"""FastAPI service. The caller's role comes from the X-API-Key header (STAFF_API_KEY or MANAGER_API_KEY);
without a key the caller is a customer. Phone calls come in through Twilio at /voice (see voice.py)."""
from __future__ import annotations

import os

from fastapi import FastAPI, Header
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from . import tracing
from .graph import SupportAgent
from .rbac import role_from_key
from .voice import build_router

tracing.setup()                                         # off unless AGENT_TRACING is console or otlp
app = FastAPI(title="Summit Lark support agent (LangGraph)", version="0.1.0")
agent = SupportAgent(store=os.getenv("VECTOR_STORE", "faiss"))
app.include_router(build_router(agent))


class ChatIn(BaseModel):
    session_id: str = Field(min_length=1, max_length=64)
    message: str = Field(min_length=1, max_length=1000)


@app.get("/health")
def health():
    return {"ok": True, "vector_store": agent.retriever.store.name, "embedder": agent.retriever.embedder.name,
            "database": agent.db.kind, "llm": getattr(agent.llm, "label", None) or "built-in rules",
            "phone": bool(os.getenv("TWILIO_AUTH_TOKEN"))}


@app.post("/chat")
def chat(body: ChatIn, x_api_key: str | None = Header(default=None)):
    return agent.chat(body.session_id, body.message, role=role_from_key(x_api_key))


@app.get("/graph", response_class=PlainTextResponse)
def graph():
    return agent.mermaid()
