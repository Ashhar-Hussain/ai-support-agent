"""MCP server: the support agent's help search and its six tools for any MCP client.

The caller's role comes from the server's setting (MCP_API_KEY, matched like the chat API's X-API-Key
header), never from a tool argument, so a model cannot raise its own access. Every call goes through the
same role checks, staff refund limit and audit log as the chat API.

Tools that change something (start a return, open a ticket, issue a refund) first build a summary and then
ask the person to confirm it through an MCP elicitation (a mid-call request on older protocol versions, an
input-required round trip on 2026-07-28). They run only after the person accepts, so a model cannot confirm on
its own; the summary is rebuilt from the arguments on every round, never taken from the client. A client that
cannot ask the person gets an error and nothing runs.

Run over stdio:            python -m agent_service.mcp_server
Run over Streamable HTTP:  python -m agent_service.mcp_server --http 8001   (endpoint: /mcp)
"""

import argparse
import os
from typing import Any

from typing import Annotated

from mcp.server.elicitation import AcceptedElicitation, CancelledElicitation, ElicitationResult
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.resolve import Elicit, Resolve
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from .graph import SupportAgent
from .lang import detect
from .rbac import authorize, role_from_key

READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
CHANGES = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False)

INSTRUCTIONS = (
    "Support tools for the Summit Lark outdoor shop. Use search_help for policy and product questions and "
    "answer only from what it returns. Customers must give the email on an order to see it. Returns, tickets "
    "and refunds ask the person to confirm before anything changes."
)


class Confirm(BaseModel):
    confirm: bool = Field(description="Yes, go ahead")


def _summary(name: str, r: dict) -> str:
    if name == "start_return":
        return f"Start a return of {r['item']} from order {r['order_id']}, with a refund of {r['refund']:.2f} USD?"
    if name == "issue_refund":
        return f"Refund {r['amount']:.2f} USD on order {r['order_id']}?"
    order = f" about order {r['order_id']}" if r.get("order_id") else ""
    return f"Open a ticket \"{r['topic']}\"{order}, with replies to {r['email']}?"


def build_server(agent: SupportAgent | None = None, role: str | None = None) -> MCPServer:
    agent = agent or SupportAgent(store=os.getenv("VECTOR_STORE", "faiss"), use_env_llm=False)
    role = role or role_from_key(os.getenv("MCP_API_KEY"))
    server = MCPServer(name="summit-lark-support", version="0.1.0", instructions=INSTRUCTIONS)

    def clean(args: dict) -> dict:
        return {k: v for k, v in args.items() if v not in (None, "")}

    def run(name: str, args: dict) -> dict:
        return agent.tools.run(name, clean(args), role, {}, False)

    def ask(name: str, args: dict) -> Elicit[Confirm] | CancelledElicitation:
        """Resolver: build the summary from the arguments and ask the person; nothing to ask if a rule refuses."""
        args = clean(args)
        if not authorize(role, name, args)[0]:
            return CancelledElicitation()
        first = getattr(agent.tools, name)(role=role, **args, confirmed=False)   # checks only, writes nothing
        if not first.get("needs_confirmation"):
            return CancelledElicitation()
        return Elicit(_summary(name, first), Confirm)

    def act(name: str, args: dict, answer: ElicitationResult[Confirm]) -> dict[str, Any]:
        args, memory = clean(args), {}
        first = agent.tools.run(name, args, role, memory, False)           # audited; refusals come back here
        if not first.get("needs_confirmation"):
            return first
        if isinstance(answer, AcceptedElicitation) and answer.data.confirm:
            return agent.tools.run(name, {**args, "confirmed": True}, role, memory, True)
        return {"status": "not_confirmed", "summary": _summary(name, first), "done": False}

    def ask_return(order_id: str, item: str, reason: str, email: str = "") -> Elicit[Confirm] | CancelledElicitation:
        return ask("start_return", {"order_id": order_id, "item": item, "reason": reason, "email": email})

    def ask_ticket(topic: str, details: str, email: str, order_id: str = "") -> Elicit[Confirm] | CancelledElicitation:
        return ask("create_ticket", {"topic": topic, "details": details, "email": email, "order_id": order_id})

    def ask_refund(order_id: str, amount: float) -> Elicit[Confirm] | CancelledElicitation:
        return ask("issue_refund", {"order_id": order_id, "amount": amount})

    @server.tool(annotations=READ_ONLY, structured_output=True)
    def search_help(question: str) -> dict[str, Any]:
        """Answer a question from the shop's help articles (English or Urdu), with the articles used as sources.
        found is false when the articles do not cover the question; then say you don't know."""
        state = {"message": question, "lang": detect(question), "role": role, "memory": {}, "trace": [], "steps": []}
        state.update(agent.knowledge_agent(state))
        state.update(agent.grounding_check(state))
        sources = [{"n": s["n"], "title": s["title"]} for s in state.get("sources", [])]
        return {"found": bool(sources), "answer": state["answer"], "sources": sources}

    @server.tool(annotations=READ_ONLY, structured_output=True)
    def get_order(order_id: str, email: str = "") -> dict[str, Any]:
        """Look up an order by its number, such as SL-10482. Customers must also give the email on the order."""
        return run("get_order", {"order_id": order_id, "email": email})

    @server.tool(annotations=CHANGES, structured_output=True)
    def start_return(order_id: str, item: str, reason: str,
                     answer: Annotated[ElicitationResult[Confirm], Resolve(ask_return)], email: str = "") -> dict[str, Any]:
        """Start a return for one delivered item. The person confirms the summary before it runs."""
        return act("start_return", {"order_id": order_id, "item": item, "reason": reason, "email": email}, answer)

    @server.tool(annotations=CHANGES, structured_output=True)
    def create_ticket(topic: str, details: str, email: str,
                      answer: Annotated[ElicitationResult[Confirm], Resolve(ask_ticket)], order_id: str = "") -> dict[str, Any]:
        """Open a ticket for defects, warranty claims and anything the other tools cannot solve."""
        return act("create_ticket", {"topic": topic, "details": details, "email": email, "order_id": order_id}, answer)

    @server.tool(annotations=CHANGES, structured_output=True)
    def issue_refund(order_id: str, amount: float,
                     answer: Annotated[ElicitationResult[Confirm], Resolve(ask_refund)]) -> dict[str, Any]:
        """Staff and managers only: refund an amount on an order (staff up to 200 USD)."""
        return act("issue_refund", {"order_id": order_id, "amount": amount}, answer)

    @server.tool(annotations=READ_ONLY, structured_output=True)
    def list_orders() -> dict[str, Any]:
        """Managers only: list all orders with their status."""
        return run("list_orders", {})

    @server.tool(annotations=CHANGES, structured_output=True)
    def handoff_to_human(reason: str) -> dict[str, Any]:
        """Pass the conversation to a person on the support team."""
        return run("handoff_to_human", {"reason": reason})

    return server


def main() -> None:
    parser = argparse.ArgumentParser(description="Support agent MCP server")
    parser.add_argument("--http", type=int, metavar="PORT", help="serve Streamable HTTP on this port instead of stdio")
    parser.add_argument("--host", default="127.0.0.1")
    a = parser.parse_args()
    server = build_server()
    if a.http:
        server.run("streamable-http", host=a.host, port=a.http)
    else:
        server.run()


if __name__ == "__main__":
    main()
