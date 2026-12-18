"""A model that tries to break the rules is stopped by the runtime."""
from agent_service.graph import SupportAgent
from agent_service.llm import ScriptedLLM

from conftest import TODAY


def call(name, args, i=1):
    return {"content": None, "tool_calls": [{"id": f"c{i}", "name": name, "args": args}]}


def test_model_cannot_refund_as_a_customer_or_skip_the_yes():
    llm = ScriptedLLM([
        call("route", {"agent": "action"}),
        call("issue_refund", {"order_id": "SL-10477", "amount": 159, "confirmed": True}),
        call("start_return", {"order_id": "SL-10477", "item": "boots", "reason": "x", "email": "omar.farooq@example.com", "confirmed": True}, 2),
        {"content": "All done!", "tool_calls": []},
    ])
    a = SupportAgent(store="faiss", llm=llm, today=TODAY)
    r = a.chat("m", "refund my boots from SL-10477 please, omar.farooq@example.com")
    assert [s["result"].get("error") for s in r["steps"]] == ["denied", "not_confirmed"]
    assert a.db.execute("SELECT COUNT(*) FROM refunds").fetchone()[0] == 0
    assert a.db.execute("SELECT COUNT(*) FROM returns").fetchone()[0] == 0
    assert "All done" not in r["reply"] and "not allowed" in r["reply"]           # the reply cannot claim what was blocked


def test_made_up_sentences_from_the_model_are_removed():
    llm = ScriptedLLM([call("route", {"agent": "knowledge"}),
                       {"content": "Express shipping costs $15 and arrives in 2 business days [1]. We also ship free to Mars in 1 day [1].", "tool_calls": []}])
    a = SupportAgent(store="faiss", llm=llm, today=TODAY)
    r = a.chat("k", "How much is express shipping?")
    assert "Mars" not in r["reply"] and "$15" in r["reply"] and r["removed"] and r["grounded"] is False


def test_bad_router_output_falls_back_to_rules():
    a = SupportAgent(store="faiss", llm=ScriptedLLM([call("route", {"agent": "something-else"})]), today=TODAY)
    assert a.chat("f", "Hi")["route"] == "smalltalk"
