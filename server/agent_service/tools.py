"""Tools with JSON schemas (for LLM function calling) and their implementations on SQLite.

Guardrails live here, so they hold whichever planner is in charge:
- every call passes role-based access control and is written to the audit log, where each entry
  carries the hash of the one before it, so a changed or deleted entry breaks the chain;
- customers see an order only with the matching email, and a wrong pair gets the same "no match";
- returns, refunds and tickets need a summary first and the customer's "yes" in the same conversation.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime

from . import tracing
from .data import RETURN_DAYS
from .rbac import authorize

S = lambda kind, desc: {"type": kind, "description": desc}  # noqa: E731
TOOL_SPECS = [
    {"name": "get_order", "description": "Look up an order by its number; customers must also give the email on the order.",
     "parameters": {"type": "object", "properties": {"order_id": S("string", "Order number like SL-10482"), "email": S("string", "Email on the order")}, "required": ["order_id"]}},
    {"name": "start_return", "description": "Start a return for one delivered item. Call once to get a summary; call again with confirmed=true only after the customer says yes.",
     "parameters": {"type": "object", "properties": {"order_id": S("string", "Order number"), "email": S("string", "Email on the order"), "item": S("string", "Product to return"), "reason": S("string", "Why"), "confirmed": S("boolean", "true only after the customer said yes")}, "required": ["order_id", "item", "reason"]}},
    {"name": "create_ticket", "description": "Open a ticket for defects, warranty claims and anything the other tools cannot solve. Summary first, then confirmed=true after a yes.",
     "parameters": {"type": "object", "properties": {"topic": S("string", "Short topic"), "details": S("string", "What happened"), "email": S("string", "Reply email"), "order_id": S("string", "Optional order number"), "confirmed": S("boolean", "true only after a yes")}, "required": ["topic", "details", "email"]}},
    {"name": "issue_refund", "description": "Staff only: refund an amount on an order. Summary first, then confirmed=true after a yes.",
     "parameters": {"type": "object", "properties": {"order_id": S("string", "Order number"), "amount": S("number", "Amount in USD"), "confirmed": S("boolean", "true only after a yes")}, "required": ["order_id", "amount"]}},
    {"name": "list_orders", "description": "Manager only: list all orders.", "parameters": {"type": "object", "properties": {}}},
    {"name": "handoff_to_human", "description": "Pass the conversation to a person on the team.",
     "parameters": {"type": "object", "properties": {"reason": S("string", "Why a person is needed")}, "required": ["reason"]}},
]

EMAIL = re.compile(r"^[\w.+-]+@[\w-]+(\.[\w-]+)+$")
GENESIS = "0" * 64


def entry_hash(ts, role, tool, args, allowed, reason, confirmed, prev_hash) -> str:
    """SHA-256 of one audit entry together with the hash of the entry before it."""
    body = json.dumps([ts, role, tool, args, int(allowed), reason, int(confirmed), prev_hash],
                      separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


class Tools:
    def __init__(self, db, today: date | None = None):
        self.db = db
        self.today = today or date.today()
        self.counter = 4100
        self.last_hash = GENESIS

    def _id(self, prefix: str) -> str:
        self.counter += 1
        return f"{prefix}-{self.counter}"

    def _audit(self, role, tool, args, allowed, reason, confirmed=False):
        """Write one audit entry. `confirmed` marks an action the person approved in this conversation."""
        ts = datetime.now().isoformat(timespec="seconds")
        args_json = json.dumps(args, default=str, sort_keys=True)
        h = entry_hash(ts, role, tool, args_json, allowed, reason, confirmed, self.last_hash)
        self.db.execute("INSERT INTO audit VALUES (?,?,?,?,?,?,?,?,?)",
                        (ts, role, tool, args_json, int(allowed), reason, int(confirmed), self.last_hash, h))
        self.db.commit()
        self.last_hash = h

    def _order(self, order_id: str):
        row = self.db.execute("SELECT * FROM orders WHERE id = ?", (str(order_id).upper(),)).fetchone()
        if not row:
            return None
        items = [dict(r) for r in self.db.execute("SELECT * FROM items WHERE order_id = ?", (row["id"],))]
        return {**dict(row), "items": items}

    def run(self, name: str, args: dict, role: str, memory: dict, user_said_yes: bool) -> dict:
        """Runs one tool call with access control, the confirmation rule and the audit log, as one trace span.
        The span records the decision, never the arguments (they can hold emails and order details)."""
        with tracing.span("tool.run", **{"tool.name": name, "agent.role": role, "tool.confirm_requested": bool(args.get("confirmed"))}) as sp:
            result = self._run(name, args, role, memory, user_said_yes)
            tracing.annotate(sp, {"tool.allowed": "error" not in result, "tool.result": result.get("error", "ok"),
                                  "tool.needs_confirmation": bool(result.get("needs_confirmation")),
                                  "tool.confirmed": bool(args.get("confirmed")) and "error" not in result})
            return result

    def _run(self, name: str, args: dict, role: str, memory: dict, user_said_yes: bool) -> dict:
        ok, why = authorize(role, name, args)
        if not ok:
            self._audit(role, name, args, False, why)
            return {"error": "denied", "why": why}
        fn = getattr(self, name, None)
        if fn is None:
            return {"error": "unknown_tool"}
        confirmed = False
        if args.get("confirmed"):
            pending = memory.get("pending")
            same = pending and pending["tool"] == name and {k: v for k, v in pending["args"].items() if k != "confirmed"} == {k: v for k, v in args.items() if k != "confirmed"}
            if not (same and user_said_yes):
                self._audit(role, name, args, False, "not_confirmed")
                return {"error": "not_confirmed"}
            confirmed = True
        result = fn(role=role, **{k: v for k, v in args.items() if k != "confirmed"}, confirmed=bool(args.get("confirmed"))) \
            if name in ("start_return", "create_ticket", "issue_refund") else fn(role=role, **args)
        if result.get("needs_confirmation"):
            memory["pending"] = {"tool": name, "args": {k: v for k, v in args.items() if k != "confirmed"}}
        elif args.get("confirmed"):
            memory.pop("pending", None)
        self._audit(role, name, args, "error" not in result, result.get("error", "ok"), confirmed)
        return result

    # ----- tools -----
    def get_order(self, role, order_id, email=None):
        o = self._order(order_id)
        if role == "customer" and (not o or not email or o["email"].lower() != str(email).lower()):
            return {"error": "no_match"}
        if not o:
            return {"error": "no_match"}
        return {"order": {k: o[k] for k in ("id", "status", "carrier", "tracking", "eta", "delivered", "placed")},
                "items": [{"name": i["name"], "size": i["size"], "qty": i["qty"], "price": i["price"]} for i in o["items"]],
                "email": o["email"]}

    def _find_item(self, o, item):
        item = (item or "").lower()
        words = set(re.findall(r"\w+", item))
        for it in o["items"]:
            name = it["name"].lower()
            if item and (item in name or words & set(re.findall(r"\w+", name)) - {"the"}):
                return it
        return o["items"][0] if len(o["items"]) == 1 and not item else None

    def start_return(self, role, order_id, item, reason, email=None, confirmed=False):
        o = self._order(order_id)
        if not o or (role == "customer" and (not email or o["email"].lower() != str(email).lower())):
            return {"error": "no_match"}
        if o["status"] == "cancelled":
            return {"error": "cancelled"}
        if o["status"] != "delivered":
            return {"error": "not_delivered"}
        it = self._find_item(o, item)
        if not it:
            return {"error": "no_item"}
        if it["final_sale"]:
            return {"error": "final_sale"}
        if (self.today - date.fromisoformat(o["delivered"])).days > RETURN_DAYS:
            return {"error": "too_late"}
        if self.db.execute("SELECT 1 FROM returns WHERE order_id = ? AND item = ?", (o["id"], it["name"])).fetchone():
            return {"error": "already_returned"}
        refund = it["price"] * it["qty"]
        if not confirmed:
            return {"needs_confirmation": True, "order_id": o["id"], "item": it["name"], "reason": reason, "refund": refund}
        rid = self._id("R")
        self.db.execute("INSERT INTO returns VALUES (?,?,?,?,?,?)", (rid, o["id"], it["name"], reason, refund, self.today.isoformat()))
        self.db.commit()
        return {"ok": True, "return_id": rid, "item": it["name"], "refund": refund, "email": o["email"]}

    def create_ticket(self, role, topic, details, email, order_id=None, confirmed=False):
        if not EMAIL.match(str(email or "")):
            return {"error": "bad_email"}
        if not confirmed:
            return {"needs_confirmation": True, "topic": topic, "email": email, "order_id": order_id}
        tid = self._id("T")
        self.db.execute("INSERT INTO tickets VALUES (?,?,?,?,?,?)", (tid, topic, details, email, order_id, self.today.isoformat()))
        self.db.commit()
        return {"ok": True, "ticket_id": tid, "email": email}

    def issue_refund(self, role, order_id, amount, confirmed=False):
        o = self._order(order_id)
        if not o:
            return {"error": "no_match"}
        amount = round(float(amount), 2)
        total = sum(i["price"] * i["qty"] for i in o["items"])
        refunded = self.db.execute("SELECT COALESCE(SUM(amount),0) FROM refunds WHERE order_id = ?", (o["id"],)).fetchone()[0]
        if amount <= 0 or amount + refunded > total:
            return {"error": "too_much"}
        if not confirmed:
            return {"needs_confirmation": True, "order_id": o["id"], "amount": amount}
        fid = self._id("F")
        self.db.execute("INSERT INTO refunds VALUES (?,?,?,?,?)", (fid, o["id"], amount, role, self.today.isoformat()))
        self.db.commit()
        return {"ok": True, "refund_id": fid, "order_id": o["id"], "amount": amount}

    def list_orders(self, role):
        return {"orders": [dict(r) for r in self.db.execute("SELECT id, email, status FROM orders ORDER BY id")]}

    def handoff_to_human(self, role, reason="customer asked"):
        return {"ok": True, "handoff_id": self._id("H"), "reason": reason}
