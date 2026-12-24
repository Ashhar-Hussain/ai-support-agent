"""Tracing for the support agent, with OpenTelemetry.

Every chat turn becomes one trace: a root span (`agent.chat`), one child span per graph node, and spans for each
model call (`llm.chat`) and each tool call (`tool.run`). The spans carry what you need to debug the agent and to watch
its latency and cost: the route the supervisor chose, the language, retrieval hits and scores, the grounding result,
each tool's decision (allowed, denied, waiting for confirmation), model latency and token counts. They never carry the
customer's words, email addresses or order details: a session is recorded only as a short hash.

Tracing is off unless you turn it on:

    AGENT_TRACING=console      print each finished span
    AGENT_TRACING=otlp         send spans to an OpenTelemetry collector at OTEL_EXPORTER_OTLP_ENDPOINT
                               (Jaeger, Grafana Tempo, Arize Phoenix or Langfuse); needs opentelemetry-exporter-otlp

LangGraph can also send its own traces to LangSmith when LANGSMITH_TRACING=true and LANGSMITH_API_KEY are set.

Run `python -m agent_service.tracing` to see the trace tree of a short scripted conversation.
"""
from __future__ import annotations

import functools
import hashlib
import os
import time
from contextlib import contextmanager

try:
    from opentelemetry import trace
except ImportError:                                     # the agent still runs, untraced, without OpenTelemetry
    trace = None

TRACER_NAME = "agent_service"
_provider = None                                        # our own provider, so tests and apps can set it at any time
_exporter = None


def setup(mode: str | None = None, exporter=None):
    """Turn tracing on. `mode` is "console", "otlp" or "memory" (default: the AGENT_TRACING variable);
    `exporter` overrides it with any OpenTelemetry span exporter. Returns the exporter, or None if tracing stays off."""
    global _provider, _exporter
    if trace is None:
        return None
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter, SimpleSpanProcessor
    mode = (mode if mode is not None else os.getenv("AGENT_TRACING", "")).strip().lower()
    if exporter is None:
        if mode == "console":
            exporter = ConsoleSpanExporter()
        elif mode == "otlp":
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
            exporter = OTLPSpanExporter()
        elif mode == "memory":
            from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
            exporter = InMemorySpanExporter()
        else:
            return None
    provider = TracerProvider(resource=Resource.create({"service.name": "ai-support-agent"}))
    provider.add_span_processor(BatchSpanProcessor(exporter) if mode == "otlp" else SimpleSpanProcessor(exporter))
    _provider, _exporter = provider, exporter
    return exporter


def reset() -> None:
    """Turn tracing off again (used by tests)."""
    global _provider, _exporter
    if _provider is not None:
        _provider.shutdown()
    _provider = _exporter = None


def _tracer():
    if trace is None:
        return None
    return (_provider or trace.get_tracer_provider()).get_tracer(TRACER_NAME)


def _set(sp, key: str, value) -> None:
    """Set one attribute, keeping only the plain types OpenTelemetry accepts."""
    if sp is None or value is None:
        return
    if isinstance(value, (bool, int, float, str)):
        sp.set_attribute(key, value)
    elif isinstance(value, (list, tuple)) and value and all(isinstance(x, (bool, int, float, str)) for x in value):
        sp.set_attribute(key, list(value))


def annotate(sp, attrs: dict) -> None:
    for k, v in attrs.items():
        _set(sp, k, v)


@contextmanager
def span(name: str, **attrs):
    """A span around a block of work; yields None when tracing is unavailable."""
    tr = _tracer()
    if tr is None:
        yield None
        return
    with tr.start_as_current_span(name) as sp:
        annotate(sp, attrs)
        yield sp


def session_ref(session_id: str) -> str:
    """A short, one-way reference to a session, so traces can be grouped without storing the session id."""
    return hashlib.sha256(str(session_id).encode()).hexdigest()[:12]


def node(name: str):
    """Decorator for a graph node: one span per call, with a few facts from the state update it returns."""
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(self, s):
            with span(f"node.{name}", **{"graph.node": name}) as sp:
                out = fn(self, s)
                if sp is not None and isinstance(out, dict) and name == "start":
                    _set(sp, "agent.lang", out.get("lang"))     # the start node only resets the turn's fields
                elif sp is not None and isinstance(out, dict):
                    for key in ("route", "lang", "grounded"):
                        if out.get(key) not in (None, ""):
                            _set(sp, f"agent.{key}", out[key])
                    if out.get("hits"):
                        _set(sp, "retrieval.hits", len(out["hits"]))
                        _set(sp, "retrieval.top_score", max(float(h.get("score", 0.0)) for h in out["hits"]))
                    if "sources" in out:
                        _set(sp, "answer.sources", len(out["sources"]))
                    if "removed" in out:
                        _set(sp, "grounding.removed_sentences", len(out["removed"]))
                    if "steps" in out:
                        _set(sp, "tools.calls", len(out["steps"]) - len(s.get("steps") or []))
                return out
        return wrapper
    return deco


class TracedLLM:
    """Wraps a model client so that each call is a `llm.chat` span with its latency and, if the server reports it,
    token usage (OpenTelemetry GenAI attribute names). Other attributes pass through to the wrapped client."""

    def __init__(self, inner):
        self.inner = inner

    def __getattr__(self, item):
        return getattr(self.inner, item)

    def chat(self, messages, tools=None):
        label = getattr(self.inner, "label", type(self.inner).__name__)
        with span("llm.chat", **{"gen_ai.operation.name": "chat", "gen_ai.request.model": getattr(self.inner, "model", label),
                                 "llm.client": label, "llm.messages": len(messages), "llm.tools_offered": len(tools or [])}) as sp:
            t0 = time.perf_counter()
            try:
                out = self.inner.chat(messages, tools=tools)
            except Exception as e:
                if sp is not None:
                    _set(sp, "error.type", type(e).__name__)
                    if trace is not None:
                        sp.set_status(trace.Status(trace.StatusCode.ERROR))
                raise
            usage = (out or {}).get("usage") or {}
            annotate(sp, {"llm.latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                          "llm.tool_calls": len((out or {}).get("tool_calls") or []),
                          "gen_ai.usage.input_tokens": usage.get("prompt_tokens"),
                          "gen_ai.usage.output_tokens": usage.get("completion_tokens")})
            return out


def render(spans) -> str:
    """The finished spans of one or more traces as an indented tree, with durations and key attributes."""
    keep = ("agent.route", "agent.lang", "agent.grounded", "retrieval.hits", "retrieval.top_score", "answer.sources",
            "grounding.removed_sentences", "tools.calls", "tool.name", "tool.allowed", "tool.result", "tool.confirmed",
            "tool.needs_confirmation", "llm.client", "llm.latency_ms", "latency_ms", "agent.role")
    by_parent: dict = {}
    for s in spans:
        by_parent.setdefault(s.parent.span_id if s.parent else None, []).append(s)
    lines: list[str] = []

    def walk(parent_id, depth):
        for s in sorted(by_parent.get(parent_id, []), key=lambda x: x.start_time):
            ms = (s.end_time - s.start_time) / 1e6
            attrs = ", ".join(f"{k.split('.')[-1]}={s.attributes[k]}" for k in keep if k in s.attributes)
            lines.append(f"{'  ' * depth}{s.name}  {ms:.1f} ms" + (f"  [{attrs}]" if attrs else ""))
            walk(s.context.span_id, depth + 1)

    walk(None, 0)
    return "\n".join(lines)


def demo() -> str:
    """Trace a short conversation offline (no model, FAISS store) and return the trace trees."""
    from datetime import date

    from .graph import SupportAgent
    exporter = setup("memory")
    agent = SupportAgent(store="faiss", today=date(2026, 12, 18), use_env_llm=False)
    for sid, msg, role in [("demo-1", "How long do I have to return something?", "customer"),
                           ("demo-2", "Where is my order SL-10482? My email is maya.chen@example.com", "customer"),
                           ("demo-3", "Please issue a refund of $50 on SL-10477", "customer")]:
        agent.chat(sid, msg, role=role)
    out = render(exporter.get_finished_spans())
    reset()
    return out


if __name__ == "__main__":
    from agent_service import tracing as _module      # the copy the agent imports, not this __main__ copy
    print(_module.demo())
