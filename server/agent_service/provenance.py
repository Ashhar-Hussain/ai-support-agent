"""Provenance for the audit log: export it as W3C PROV-O and check it with SHACL.

Every tool call in the audit log becomes a `prov:Activity`. A return, ticket or refund that
was carried out after the person said yes becomes an `ex:ConsequentialAction` that was
informed by two earlier activities: the summary the agent showed (`ex:SummaryShown`) and the
person's confirmation (`ex:HumanConfirmation`). Each entry keeps its hash and the hash of the
entry before it, so `verify_chain` finds any entry that was changed, deleted or reordered.

The export holds no personal data: arguments are kept only as a SHA-256 digest, plus the
refund amount, which the refund-limit check needs.

`check` validates the graph against `shapes.ttl`. The shapes are written with two ideas of
the EU AI Act in mind, automatic record-keeping (Article 12) and human oversight (Article 14):
every call is recorded with time, tool, role, outcome and hash; every consequential action has
a recorded summary and confirmation; no staff refund above the limit was allowed; and no email
address appears in the record. This is an engineering check, not a legal assessment.

Run `python -m agent_service.provenance` for a short demo session, its Turtle export and
the check result.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from rdflib import RDF, RDFS, XSD, BNode, Graph, Literal, Namespace, URIRef

from .tools import GENESIS, entry_hash

PROV = Namespace("http://www.w3.org/ns/prov#")
EX = Namespace("https://github.com/Ashhar-Hussain/ai-support-agent/ns#")
BASE = "https://github.com/Ashhar-Hussain/ai-support-agent/audit/"
SHAPES = Path(__file__).with_name("shapes.ttl")
CONSEQUENTIAL = ("start_return", "create_ticket", "issue_refund")
COLUMNS = ("ts", "role", "tool", "args", "allowed", "reason", "confirmed", "prev_hash", "hash")


def read_rows(db) -> list[dict]:
    """Audit entries in chain order (by following the hashes, not the storage order)."""
    rows = [dict(zip(COLUMNS, tuple(r))) for r in db.execute(
        "SELECT ts, role, tool, args, allowed, reason, confirmed, prev_hash, hash FROM audit")]
    by_prev = {r["prev_hash"]: r for r in rows}
    ordered, prev = [], GENESIS
    while prev in by_prev and len(ordered) < len(rows):
        ordered.append(by_prev[prev])
        prev = by_prev[prev]["hash"]
    return ordered + [r for r in rows if r not in ordered]   # entries off the chain stay visible


def verify_chain(rows: list[dict]) -> tuple[bool, int | None]:
    """(True, None) if every entry's hash matches its content and links to the one before;
    otherwise (False, index of the first bad entry)."""
    prev = GENESIS
    for i, r in enumerate(rows):
        expected = entry_hash(r["ts"], r["role"], r["tool"], r["args"], r["allowed"], r["reason"],
                              r["confirmed"] or 0, prev)
        if r["prev_hash"] != prev or r["hash"] != expected:
            return False, i
        prev = r["hash"]
    return True, None


def _bare(args: dict) -> dict:
    return {k: v for k, v in args.items() if k != "confirmed"}


def to_graph(rows: list[dict]) -> Graph:
    """PROV-O graph of the audit entries (in chain order)."""
    g = Graph()
    g.bind("prov", PROV)
    g.bind("ex", EX)
    agent = URIRef(BASE + "agent")
    g.add((agent, RDF.type, PROV.SoftwareAgent))
    g.add((agent, RDFS.label, Literal("AI support agent")))
    summaries = {}                                   # (role, tool, bare args) -> latest summary activity
    for i, r in enumerate(rows):
        args = json.loads(r["args"] or "{}")
        call = URIRef(f"{BASE}call/{i + 1}")
        role = URIRef(f"{BASE}role/{r['role']}")
        g.add((role, RDF.type, PROV.Agent))
        g.add((role, RDF.type, EX.Role))
        g.add((role, RDFS.label, Literal(r["role"])))
        g.add((call, RDF.type, PROV.Activity))
        g.add((call, RDF.type, EX.ToolCall))
        g.add((call, PROV.startedAtTime, Literal(r["ts"], datatype=XSD.dateTime)))
        g.add((call, PROV.wasAssociatedWith, agent))
        g.add((call, PROV.wasAssociatedWith, role))
        g.add((call, EX.tool, Literal(r["tool"])))
        g.add((call, EX.allowed, Literal(bool(r["allowed"]))))
        g.add((call, EX.outcome, Literal(r["reason"])))
        g.add((call, EX.argumentsDigest, Literal(hashlib.sha256((r["args"] or "").encode("utf-8")).hexdigest())))
        g.add((call, EX.entryHash, Literal(r["hash"])))
        g.add((call, EX.previousEntryHash, Literal(r["prev_hash"])))
        if r["tool"] == "issue_refund" and args.get("amount") is not None:
            g.add((call, EX.amount, Literal(float(args["amount"]), datatype=XSD.decimal)))
        key = (r["role"], r["tool"], json.dumps(_bare(args), sort_keys=True))
        if r["tool"] in CONSEQUENTIAL and r["allowed"] and not args.get("confirmed"):
            g.add((call, RDF.type, EX.SummaryShown))
            summaries[key] = call
        if r["tool"] in CONSEQUENTIAL and r["allowed"] and args.get("confirmed"):
            g.add((call, RDF.type, EX.ConsequentialAction))
            if r["confirmed"]:
                ok = URIRef(f"{BASE}confirmation/{i + 1}")
                person = URIRef(f"{BASE}person/{r['role']}")
                g.add((person, RDF.type, PROV.Person))
                g.add((ok, RDF.type, PROV.Activity))
                g.add((ok, RDF.type, EX.HumanConfirmation))
                g.add((ok, PROV.wasAssociatedWith, person))
                g.add((ok, PROV.endedAtTime, Literal(r["ts"], datatype=XSD.dateTime)))
                g.add((call, PROV.wasInformedBy, ok))
            if key in summaries:
                g.add((call, PROV.wasInformedBy, summaries.pop(key)))
    log = URIRef(BASE + "log")
    export = BNode()
    g.add((log, RDF.type, PROV.Entity))
    g.add((log, RDF.type, EX.AuditLog))
    g.add((log, EX.entries, Literal(len(rows))))
    g.add((log, EX.headHash, Literal(rows[-1]["hash"] if rows else GENESIS)))
    g.add((log, PROV.wasGeneratedBy, export))
    g.add((export, RDF.type, PROV.Activity))
    g.add((export, PROV.endedAtTime, Literal(datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                             datatype=XSD.dateTime)))
    return g


def check(graph: Graph) -> tuple[bool, list[str]]:
    """Validate a provenance graph against shapes.ttl; returns (conforms, messages)."""
    from pyshacl import validate
    shapes = Graph().parse(SHAPES, format="turtle")
    conforms, report, _ = validate(graph, shacl_graph=shapes, advanced=True, allow_warnings=True)
    sh = Namespace("http://www.w3.org/ns/shacl#")
    messages = sorted({f"{report.value(res, sh.focusNode)}: {report.value(res, sh.resultMessage)}"
                       for res in report.subjects(RDF.type, sh.ValidationResult)})
    return bool(conforms), messages


def export(db) -> tuple[Graph, dict]:
    """Graph and a short summary for the audit log in `db`."""
    rows = read_rows(db)
    intact, bad = verify_chain(rows)
    g = to_graph(rows)
    conforms, messages = check(g)
    return g, {"entries": len(rows), "chain_intact": intact, "first_bad_entry": bad,
               "conforms": conforms, "violations": messages}


def demo() -> dict:
    """A short session: a customer return with confirmation, a staff refund over the limit, a
    manager listing orders. Returns the summary and writes the Turtle file next to this module."""
    from datetime import date
    from .data import create_db
    from .tools import Tools
    t = Tools(create_db(date(2026, 12, 18)), today=date(2026, 12, 18))
    mem = {}
    ret = {"order_id": "SL-10477", "email": "omar.farooq@example.com",
           "item": "Granite Peak Hiking Boots", "reason": "too small"}
    t.run("start_return", ret, "customer", mem, False)
    t.run("start_return", {**ret, "confirmed": True}, "customer", mem, True)
    t.run("issue_refund", {"order_id": "SL-10477", "amount": 350}, "staff", {}, False)
    t.run("list_orders", {}, "manager", {}, False)
    g, summary = export(t.db)
    out = Path(__file__).resolve().parents[1] / "eval" / "audit_provenance_demo.ttl"
    g.serialize(out, format="turtle")
    return {**summary, "turtle": str(out)}


if __name__ == "__main__":
    print(json.dumps(demo(), indent=1))
