"""Tracing: one trace per turn, spans for nodes, tools and model calls, and no personal data in any span."""
import pytest

from agent_service import tracing
from agent_service.graph import SupportAgent
from agent_service.llm import ScriptedLLM

from conftest import TODAY


@pytest.fixture
def spans():
    exporter = tracing.setup("memory")
    yield exporter
    tracing.reset()


def names(exporter):
    return [s.name for s in exporter.get_finished_spans()]


def test_a_turn_is_one_trace_with_a_span_per_node(spans, faiss_agent):
    faiss_agent.chat("t1", "How long do I have to return something?")
    done = spans.get_finished_spans()
    root = next(s for s in done if s.name == "agent.chat")
    assert root.attributes["agent.route"] == "knowledge" and root.attributes["agent.grounded"] is True
    nodes = [s for s in done if s.name.startswith("node.")]
    assert [s.name for s in sorted(nodes, key=lambda x: x.start_time)] == [
        "node.start", "node.supervisor", "node.knowledge_agent", "node.grounding_check", "node.respond"]
    assert all(s.context.trace_id == root.context.trace_id and s.parent.span_id == root.context.span_id for s in nodes)
    know = next(s for s in nodes if s.name == "node.knowledge_agent")
    assert know.attributes["retrieval.hits"] > 0 and know.attributes["answer.sources"] >= 1


def test_tool_spans_record_the_decision(spans, faiss_agent):
    faiss_agent.chat("t2", "Where is my order SL-10482? My email is maya.chen@example.com")
    faiss_agent.chat("t3", "Please issue a refund of $50 on SL-10477")            # customers may not refund
    tools = [s for s in spans.get_finished_spans() if s.name == "tool.run"]
    lookup = next(s for s in tools if s.attributes["tool.name"] == "get_order")
    refund = next(s for s in tools if s.attributes["tool.name"] == "issue_refund")
    assert lookup.attributes["tool.allowed"] is True and lookup.attributes["tool.result"] == "ok"
    assert refund.attributes["tool.allowed"] is False and refund.attributes["tool.result"] == "denied"
    action = next(s for s in spans.get_finished_spans() if s.name == "node.action_agent")
    assert lookup.parent.span_id in {s.context.span_id for s in spans.get_finished_spans() if s.name == "node.action_agent"}
    assert action.attributes["tools.calls"] == 1


def test_confirmation_is_visible_in_the_trace(spans, faiss_agent):
    faiss_agent.chat("t4", "I want to return the boots from SL-10477, email omar.farooq@example.com, they're too small")
    faiss_agent.chat("t4", "yes")
    ret = [s for s in spans.get_finished_spans() if s.name == "tool.run" and s.attributes["tool.name"] == "start_return"]
    assert [s.attributes["tool.needs_confirmation"] for s in ret] == [True, False]
    assert ret[-1].attributes["tool.confirmed"] is True and ret[-1].attributes["tool.result"] == "ok"


def test_no_personal_data_in_any_span(spans, faiss_agent):
    secrets = ["maya.chen@example.com", "SL-10482", "Where is my order", "t5-session"]
    faiss_agent.chat("t5-session", "Where is my order SL-10482? My email is maya.chen@example.com")
    for s in spans.get_finished_spans():
        for k, v in s.attributes.items():
            text = str(v)
            assert "@" not in text, (s.name, k)
            assert not any(x.lower() in text.lower() for x in secrets), (s.name, k, text)
    root = next(s for s in spans.get_finished_spans() if s.name == "agent.chat")
    assert root.attributes["session.ref"] == tracing.session_ref("t5-session") != "t5-session"


def test_model_calls_get_their_own_spans(spans):
    llm = ScriptedLLM([{"content": None, "tool_calls": [{"id": "1", "name": "route", "args": {"agent": "smalltalk"}}],
                        "usage": {"prompt_tokens": 42, "completion_tokens": 3}}])
    agent = SupportAgent(store="faiss", today=TODAY, llm=llm, use_env_llm=False)
    agent.chat("t6", "Good morning!")
    call = next(s for s in spans.get_finished_spans() if s.name == "llm.chat")
    assert call.attributes["llm.client"] == "scripted" and call.attributes["llm.tool_calls"] == 1
    assert call.attributes["gen_ai.usage.input_tokens"] == 42 and call.attributes["gen_ai.usage.output_tokens"] == 3
    assert call.parent is not None                                               # inside the supervisor's span


def test_tracing_is_off_by_default(faiss_agent):
    tracing.reset()
    assert tracing.setup("") is None                                            # nothing configured: no exporter
    assert faiss_agent.chat("t7", "Hello")["reply"]                              # and the agent works as before


def test_render_draws_the_tree(spans, faiss_agent):
    faiss_agent.chat("t8", "Please issue a refund of $50 on SL-10477")
    tree = tracing.render(spans.get_finished_spans()).splitlines()
    assert tree[0].startswith("agent.chat")
    assert any(line.startswith("    tool.run") and "allowed=False" in line for line in tree)
