"""The MCP server, tested in-process with a real MCP client."""
import anyio
import pytest
from mcp import Client
from mcp.types import ElicitResult

from agent_service.mcp_server import build_server
from conftest import TODAY
from agent_service.graph import SupportAgent

TOOLS = {"search_help", "get_order", "start_return", "create_ticket", "issue_refund", "list_orders", "handoff_to_human"}


async def accept(context, params):
    accept.asked.append(params.message)
    return ElicitResult(action="accept", content={"confirm": True})
accept.asked = []


async def decline(context, params):
    return ElicitResult(action="decline")


def call(agent, role, tool, args, elicit=None, mode="auto"):
    async def go():
        async with Client(build_server(agent, role=role), elicitation_callback=elicit, mode=mode) as c:
            res = await c.call_tool(tool, args)
            return res.structured_content
    return anyio.run(go)


@pytest.fixture
def shop():
    return SupportAgent(store="faiss", today=TODAY, use_env_llm=False)


def test_lists_all_tools_with_hints(shop):
    async def go():
        async with Client(build_server(shop, role="customer")) as c:
            return (await c.list_tools()).tools
    tools = {t.name: t for t in anyio.run(go)}
    assert set(tools) == TOOLS
    assert tools["search_help"].annotations.read_only_hint is True
    assert tools["start_return"].annotations.read_only_hint is False


def test_search_help_answers_with_sources_and_admits_gaps(shop):
    out = call(shop, "customer", "search_help", {"question": "How many days do I have to return an item?"})
    assert out["found"] and out["sources"] and "30" in out["answer"]
    out = call(shop, "customer", "search_help", {"question": "Who won the cricket match yesterday?"})
    assert out["found"] is False and out["sources"] == []


def test_customer_needs_the_matching_email(shop):
    assert call(shop, "customer", "get_order", {"order_id": "SL-10482"})["error"] == "no_match"
    assert call(shop, "customer", "get_order", {"order_id": "SL-10482", "email": "someone@example.com"})["error"] == "no_match"
    found = call(shop, "customer", "get_order", {"order_id": "SL-10482", "email": "maya.chen@example.com"})
    assert found["order"]["status"] == "shipped" and found["items"][0]["name"] == "Ridgeline Rain Jacket"


@pytest.mark.parametrize("mode", ["auto", "legacy"])      # 2026-07-28 round trip, and the older mid-call request
def test_return_runs_only_after_the_person_confirms(shop, mode):
    args = {"order_id": "SL-10455", "email": "maya.chen@example.com", "item": "water filter", "reason": "It leaks"}
    out = call(shop, "customer", "start_return", args, elicit=decline, mode=mode)
    assert out["done"] is False and out["status"] == "not_confirmed"
    assert shop.db.execute("SELECT COUNT(*) FROM returns").fetchone()[0] == 0

    accept.asked.clear()
    out = call(shop, "customer", "start_return", args, elicit=accept, mode=mode)
    assert out["ok"] and out["refund"] == 39
    assert "Cascade Water Filter" in accept.asked[0] and "39.00 USD" in accept.asked[0]
    assert shop.db.execute("SELECT COUNT(*) FROM returns").fetchone()[0] == 1


def test_without_a_way_to_ask_nothing_changes(shop):
    args = {"topic": "Broken zip", "details": "Zip broke on day 2", "email": "lena.ortiz@example.com"}
    async def go():
        async with Client(build_server(shop, role="customer")) as c:        # declares no way to ask the person
            try:
                res = await c.call_tool("create_ticket", args)
            except Exception as e:                                          # raised inside the session, not as a group
                return str(e)
            return res.content[0].text if res.is_error else "ran"
    assert "elicitation" in anyio.run(go)
    assert shop.db.execute("SELECT COUNT(*) FROM tickets").fetchone()[0] == 0


def test_refused_actions_never_ask_the_person(shop):
    accept.asked.clear()
    out = call(shop, "customer", "start_return", {"order_id": "SL-10391", "email": "lena.ortiz@example.com", "item": "tent", "reason": "x"}, elicit=accept)
    assert out["error"] == "too_late" and accept.asked == []


def test_role_comes_from_the_server_not_the_model(shop):
    assert call(shop, "customer", "issue_refund", {"order_id": "SL-10455", "amount": 10}, elicit=accept)["error"] == "denied"
    assert call(shop, "staff", "issue_refund", {"order_id": "SL-10477", "amount": 159}, elicit=accept)["ok"]
    assert call(shop, "customer", "list_orders", {})["error"] == "denied"
    assert len(call(shop, "manager", "list_orders", {})["orders"]) >= 5
    denied = shop.db.execute("SELECT COUNT(*) FROM audit WHERE allowed = 0").fetchone()[0]
    assert denied >= 2


def test_staff_refund_limit_holds(shop):
    assert call(shop, "staff", "issue_refund", {"order_id": "SL-10391", "amount": 249}, elicit=accept)["why"] == "limit"
