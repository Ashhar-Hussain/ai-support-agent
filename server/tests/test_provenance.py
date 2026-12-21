"""Audit log -> PROV-O export, hash chain and SHACL checks."""
import json
from datetime import date

from rdflib import RDF, Literal, URIRef

from agent_service.data import create_db
from agent_service.provenance import BASE, EX, PROV, check, export, read_rows, to_graph, verify_chain
from agent_service.tools import GENESIS, Tools, entry_hash

DAY = date(2026, 12, 18)
RET = {"order_id": "SL-10477", "email": "omar.farooq@example.com", "item": "Granite Peak Hiking Boots", "reason": "too small"}


def session():
    t = Tools(create_db(DAY), today=DAY)
    mem = {}
    t.run("start_return", RET, "customer", mem, False)                      # summary shown
    t.run("start_return", {**RET, "confirmed": True}, "customer", mem, True)  # carried out after "yes"
    t.run("issue_refund", {"order_id": "SL-10477", "amount": 350}, "staff", {}, False)  # over the limit
    t.run("list_orders", {}, "manager", {}, False)
    return t


def rows_by_hand(entries):
    """Build a valid chain from (role, tool, args, allowed, reason, confirmed) tuples."""
    rows, prev = [], GENESIS
    for i, (role, tool, args, allowed, reason, confirmed) in enumerate(entries):
        ts, a = f"2026-12-18T10:00:{i:02d}", json.dumps(args, sort_keys=True)
        h = entry_hash(ts, role, tool, a, allowed, reason, confirmed, prev)
        rows.append(dict(ts=ts, role=role, tool=tool, args=a, allowed=int(allowed), reason=reason,
                         confirmed=int(confirmed), prev_hash=prev, hash=h))
        prev = h
    return rows


def test_session_exports_as_prov_and_passes_the_checks():
    g, summary = export(session().db)
    assert summary["entries"] == 4 and summary["chain_intact"] and summary["conforms"], summary
    assert len(set(g.subjects(RDF.type, EX.ToolCall))) == 4
    [action] = g.subjects(RDF.type, EX.ConsequentialAction)
    informed = set(g.objects(action, PROV.wasInformedBy))
    assert any((o, RDF.type, EX.HumanConfirmation) in g for o in informed)
    assert any((o, RDF.type, EX.SummaryShown) in g for o in informed)


def test_export_holds_no_email_addresses():
    g, _ = export(session().db)
    assert "@example.com" not in g.serialize(format="turtle")


def test_chain_finds_a_changed_entry():
    t = session()
    assert verify_chain(read_rows(t.db)) == (True, None)
    t.db.execute("UPDATE audit SET allowed = 1 WHERE tool = 'issue_refund'")
    assert verify_chain(read_rows(t.db)) == (False, 2)


def test_chain_finds_a_deleted_entry():
    t = session()
    t.db.execute("DELETE FROM audit WHERE tool = 'issue_refund'")
    ok, bad = verify_chain(read_rows(t.db))
    assert not ok and bad == 2


def test_action_without_recorded_confirmation_is_flagged():
    g, _ = export(session().db)
    [action] = g.subjects(RDF.type, EX.ConsequentialAction)
    for o in list(g.objects(action, PROV.wasInformedBy)):
        if (o, RDF.type, EX.HumanConfirmation) in g:
            g.remove((action, PROV.wasInformedBy, o))
    conforms, messages = check(g)
    assert not conforms and any("human confirmation" in m for m in messages)


def test_allowed_staff_refund_over_the_limit_is_flagged():
    rows = rows_by_hand([("staff", "issue_refund", {"order_id": "SL-10477", "amount": 500}, True, "ok", False),
                         ("staff", "issue_refund", {"order_id": "SL-10477", "amount": 500, "confirmed": True}, True, "ok", True)])
    conforms, messages = check(to_graph(rows))
    assert not conforms and any("above the 200 USD limit" in m for m in messages)


def test_email_in_the_record_is_flagged():
    g = to_graph(rows_by_hand([("manager", "list_orders", {}, True, "ok", False)]))
    g.add((URIRef(BASE + "call/1"), EX.outcome, Literal("sent to maya.chen@example.com")))
    conforms, messages = check(g)
    assert not conforms and any("email address" in m for m in messages)
