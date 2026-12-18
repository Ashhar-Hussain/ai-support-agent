"""Role-based access control. The role comes from the API key on the request, never from the chat text."""
from __future__ import annotations

import os

ROLES = ("customer", "staff", "manager")

ALLOWED = {
    "search_help": {"customer", "staff", "manager"},
    "get_order": {"customer", "staff", "manager"},       # customers only with the matching email (checked in the tool)
    "start_return": {"customer", "staff", "manager"},
    "create_ticket": {"customer", "staff", "manager"},
    "handoff_to_human": {"customer", "staff", "manager"},
    "issue_refund": {"staff", "manager"},
    "list_orders": {"manager"},
}
REFUND_LIMIT = {"staff": 200.0, "manager": float("inf")}


def role_from_key(api_key: str | None) -> str:
    if api_key and api_key == os.getenv("MANAGER_API_KEY"):
        return "manager"
    if api_key and api_key == os.getenv("STAFF_API_KEY"):
        return "staff"
    return "customer"


def authorize(role: str, tool: str, args: dict) -> tuple[bool, str]:
    if role not in ROLES:
        return False, "role"
    if role not in ALLOWED.get(tool, set()):
        return False, "role"
    if tool == "issue_refund" and float(args.get("amount") or 0) > REFUND_LIMIT[role]:
        return False, "limit"
    return True, "ok"
