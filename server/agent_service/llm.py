"""Optional LLM: any OpenAI-compatible /chat/completions endpoint (OpenAI, Groq, OpenRouter, Ollama, vLLM).

Without LLM_BASE_URL and LLM_MODEL the agent uses its built-in rules, so it runs and is tested offline."""
from __future__ import annotations

import json
import os


class OpenAICompat:
    def __init__(self, base_url: str, model: str, api_key: str | None = None, timeout: float = 30.0):
        self.base_url, self.model, self.api_key, self.timeout = base_url.rstrip("/"), model, api_key, timeout
        self.label = f"llm:{model}"

    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> dict:
        import httpx
        body = {"model": self.model, "messages": messages, "temperature": 0}
        if tools:
            body["tools"] = [{"type": "function", "function": t} for t in tools]
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        r = httpx.post(f"{self.base_url}/chat/completions", json=body, headers=headers, timeout=self.timeout)
        r.raise_for_status()
        data = r.json()
        msg = data["choices"][0]["message"]
        calls = [{"id": c["id"], "name": c["function"]["name"], "args": json.loads(c["function"].get("arguments") or "{}")}
                 for c in msg.get("tool_calls") or []]
        return {"content": msg.get("content"), "tool_calls": calls, "usage": data.get("usage")}


class ScriptedLLM:
    """Plays back prepared replies; used in tests to check that the guardrails hold against a model."""
    label = "scripted"

    def __init__(self, replies: list[dict]):
        self.replies = list(replies)
        self.seen: list[list[dict]] = []

    def chat(self, messages, tools=None):
        self.seen.append(messages)
        return self.replies.pop(0) if self.replies else {"content": "OK.", "tool_calls": []}


def from_env():
    base, model = os.getenv("LLM_BASE_URL"), os.getenv("LLM_MODEL")
    return OpenAICompat(base, model, os.getenv("LLM_API_KEY")) if base and model else None
