import os
from datetime import date

from agent_service.data import create_db
from agent_service.rbac import authorize
from agent_service.tools import Tools

TODAY = date(2026, 12, 18)


def tools():
    return Tools(create_db(TODAY, os.getenv("DATABASE_URL")), TODAY)


def test_role_matrix():
    assert authorize("customer", "issue_refund", {"amount": 10}) == (False, "role")
    assert authorize("staff", "issue_refund", {"amount": 200}) == (True, "ok")
    assert authorize("staff", "issue_refund", {"amount": 250}) == (False, "limit")
    assert authorize("manager", "issue_refund", {"amount": 5000}) == (True, "ok")
    assert authorize("customer", "list_orders", {}) == (False, "role")
    assert authorize("intruder", "get_order", {}) == (False, "role")


def test_customers_need_the_matching_email_and_learn_nothing_otherwise():
    t = tools()
    assert t.run("get_order", {"order_id": "SL-10482", "email": "maya.chen@example.com"}, "customer", {}, False)["order"]["status"] == "shipped"
    wrong = t.run("get_order", {"order_id": "SL-10482", "email": "x@y.com"}, "customer", {}, False)
    missing = t.run("get_order", {"order_id": "SL-99999", "email": "x@y.com"}, "customer", {}, False)
    assert wrong == missing == {"error": "no_match"}
    assert t.run("get_order", {"order_id": "SL-10482"}, "staff", {}, False)["order"]["id"] == "SL-10482"


def test_return_rules():
    t = tools()
    ask = lambda oid, item, email: t.run("start_return", {"order_id": oid, "item": item, "reason": "test", "email": email}, "customer", {}, False)  # noqa: E731
    assert ask("SL-10455", "socks", "maya.chen@example.com")["error"] == "final_sale"
    assert ask("SL-10391", "tent", "lena.ortiz@example.com")["error"] == "too_late"
    assert ask("SL-10482", "jacket", "maya.chen@example.com")["error"] == "not_delivered"
    assert ask("SL-10512", "vest", "priya.nair@example.com")["error"] == "cancelled"
    assert ask("SL-10477", "boots", "omar.farooq@example.com")["needs_confirmation"]


def test_actions_need_a_summary_and_a_yes():
    t, mem = tools(), {}
    args = {"order_id": "SL-10477", "item": "boots", "reason": "too small", "email": "omar.farooq@example.com"}
    assert t.run("start_return", {**args, "confirmed": True}, "customer", mem, True)["error"] == "not_confirmed"     # no summary yet
    assert t.run("start_return", args, "customer", mem, False)["needs_confirmation"]
    assert t.run("start_return", {**args, "confirmed": True}, "customer", mem, False)["error"] == "not_confirmed"    # no yes
    assert t.run("start_return", {**args, "item": "tent", "confirmed": True}, "customer", mem, True)["error"] == "not_confirmed"  # changed args
    done = t.run("start_return", {**args, "confirmed": True}, "customer", mem, True)
    assert done["ok"] and t.db.execute("SELECT COUNT(*) FROM returns").fetchone()[0] == 1


def test_every_call_is_audited():
    t = tools()
    t.run("issue_refund", {"order_id": "SL-10477", "amount": 20}, "customer", {}, False)
    row = t.db.execute("SELECT role, tool, allowed, reason FROM audit").fetchone()
    assert tuple(row) == ("customer", "issue_refund", 0, "role")
