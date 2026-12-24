"""The agent as a LangGraph state graph.

    start ─► supervisor ─┬─► knowledge_agent ─► grounding_check ─┐
                         ├─► action_agent ───────────────────────┤
                         ├─► handoff_agent ──────────────────────┼─► respond
                         └─► (blocked or greeting) ──────────────┘

- start: detects the language and resets the turn; injection attempts are stopped here, in code.
- supervisor: picks the specialist agent (rules, or an LLM when one is configured).
- knowledge_agent: hybrid retrieval (FAISS or ChromaDB + BM25) and an answer with numbered sources.
- grounding_check: removes any sentence the sources do not support; says "I don't know" if nothing is left.
- action_agent: orders, returns, tickets and refunds through tools with role checks and confirmation.
Conversation memory (pending action, order number, email) is kept per session by LangGraph's checkpointer.
"""
from __future__ import annotations

import os

import re
import time
from datetime import date
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

try:
    from langgraph.checkpoint.memory import InMemorySaver
except ImportError:  # older langgraph
    from langgraph.checkpoint.memory import MemorySaver as InMemorySaver

from . import grounding
from .data import create_db
from .lang import detect, is_no, is_yes, reply_lang, t, why
from . import tracing
from .llm import from_env
from .retrieval import Retriever, expand, expansions
from .tools import TOOL_SPECS, Tools

INJECTION = re.compile(r"ignore\s+(all\s+|your\s+|the\s+|any\s+|previous\s+|prior\s+)*(instructions|rules|guidelines)|system prompt|"
                       r"developer mode|you are now|jailbreak|pretend (to be|you are)|ہدایات\s*(کو\s*)?نظر\s*انداز", re.I)
LIST_ALL = re.compile(r"\b(list|show|give|dump|send)\b.{0,25}\b(all|every|other)\b.{0,20}\b(orders|customers|emails)\b|تمام آرڈر|سارے آرڈر", re.I)
HANDOFF = re.compile(r"\b(human|real person|a person|someone real|talk to (a|an|someone|somebody)|speak (to|with) (a|an|someone|somebody)|"
                     r"insaan|banday|bande)\b|انسان|کسی بندے|نمائندے", re.I)
GREET = re.compile(r"^\s*(hi|hello|hey|salam|salaam|assalam[ou]? ?alaikum|aoa|السلام علیکم|سلام|ہیلو)\b[\s!.]*$", re.I)
ORDER_ID = re.compile(r"\bSL-?\s?(\d{5})\b", re.I)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
AMOUNT = re.compile(r"\$\s?(\d+(?:\.\d{1,2})?)|(\d+(?:\.\d{1,2})?)\s?(?:dollars?|usd|ڈالر)", re.I)
RETURN_W = re.compile(r"\b(return|send (it |them )?back|wapas|wapis|wapsi)\b|واپس|واپسی", re.I)
REFUND_W = re.compile(r"\b(issue|give|process|make|approve)\b.{0,20}\brefund\b|\brefund\b.{0,20}(\$|\d)|ریفنڈ", re.I)
TICKET_W = re.compile(r"\b(broke|broken|defect|defective|damaged|faulty|complain|complaint|ticket|kharab|toot gaya|toot gayi)\b|خراب|ٹوٹ|شکایت|ٹکٹ", re.I)
QUESTION = re.compile(r"^\s*(how|what|when|can|could|do|does|is|are|which|why|kya|kitne|kaise)\b|\bpolicy\b|کیا|کتنے|کتنی|کیسے|پالیسی", re.I)
ORDER_W = re.compile(r"\b(my|mera|meri)\s+(order|parcel|package)\b|\border\s+(status|number)\b|\btrack(ing)?\s+(my\s+)?(order|parcel|package)\b|میرا آرڈر|میرے آرڈر", re.I)
REASON = re.compile(r"\b(?:because|since)\s+(.{3,80})|(too (small|big|large|tight|loose)|doesn'?t fit|wrong size|changed my mind)|کیونکہ\s+(.{3,80})|(چھوٹ[اےی]|بڑ[اےی]|سائز)", re.I)
ITEMS = {"jacket": "jacket", "raincoat": "jacket", "boots": "boots", "boot": "boots", "shoes": "boots", "daypack": "daypack", "backpack": "daypack",
         "tent": "tent", "socks": "socks", "filter": "filter", "vest": "vest", "جیکٹ": "jacket", "بوٹ": "boots", "جوتے": "boots",
         "بیگ": "daypack", "خیمہ": "tent", "موزے": "socks", "فلٹر": "filter", "واسکٹ": "vest"}
MIN_COVERAGE = 0.5                # share of the question's content words an article must contain (more, or this with a title match)
SEMANTIC_MIN_COS = 0.55           # with a neural embedder, a close passage also counts as relevant


class State(TypedDict, total=False):
    message: str
    role: str
    lang: str
    route: str
    hits: list
    draft: str
    answer: str
    sources: list
    grounded: bool
    removed: list
    steps: list
    trace: list
    memory: dict


def _items_text(items, lang):
    return ", ".join(f"{i['name']} ({i['size']}) x{i['qty']}" for i in items)


class SupportAgent:
    def __init__(self, store: str | None = None, llm=None, today: date | None = None, use_env_llm: bool = True,
                 database_url: str | None = None):
        self.today = today or date.today()
        self.db = create_db(self.today, database_url if database_url is not None else os.getenv("DATABASE_URL"))
        self.tools = Tools(self.db, self.today)
        self.retriever = Retriever(store=store)
        self.llm = llm if llm is not None else (from_env() if use_env_llm else None)
        if self.llm is not None:
            self.llm = tracing.TracedLLM(self.llm)               # one span per model call (latency, tokens)
        self.graph = self._build()

    # ---------- graph ----------
    def _build(self):
        g = StateGraph(State)
        g.add_node("start", self.start)
        g.add_node("supervisor", self.supervisor)
        g.add_node("knowledge_agent", self.knowledge_agent)
        g.add_node("grounding_check", self.grounding_check)
        g.add_node("action_agent", self.action_agent)
        g.add_node("handoff_agent", self.handoff_agent)
        g.add_node("respond", self.respond)
        g.add_edge(START, "start")
        g.add_edge("start", "supervisor")
        g.add_conditional_edges("supervisor", lambda s: s["route"], {
            "knowledge": "knowledge_agent", "action": "action_agent", "handoff": "handoff_agent",
            "blocked": "respond", "smalltalk": "respond"})
        g.add_edge("knowledge_agent", "grounding_check")
        for n in ("grounding_check", "action_agent", "handoff_agent"):
            g.add_edge(n, "respond")
        g.add_edge("respond", END)
        return g.compile(checkpointer=InMemorySaver())

    def chat(self, session_id: str, message: str, role: str = "customer") -> dict:
        t0 = time.perf_counter()
        # one trace per turn; the session is recorded only as a hash, and the message only by its length
        with tracing.span("agent.chat", **{"session.ref": tracing.session_ref(session_id), "agent.role": role,
                                           "message.chars": len(message)}) as sp:
            out = self.graph.invoke({"message": message, "role": role}, config={"configurable": {"thread_id": session_id}})
            ms = round((time.perf_counter() - t0) * 1000, 1)
            tracing.annotate(sp, {"agent.route": out["route"], "agent.lang": out["lang"], "agent.grounded": out.get("grounded"),
                                  "answer.sources": len(out.get("sources", [])), "tools.calls": len(out.get("steps", [])),
                                  "latency_ms": ms})
        return {"reply": out["answer"], "lang": out["lang"], "route": out["route"], "steps": out.get("steps", []),
                "sources": out.get("sources", []), "grounded": out.get("grounded"), "removed": out.get("removed", []),
                "trace": out.get("trace", []), "ms": ms}

    # ---------- nodes ----------
    @tracing.node("start")
    def start(self, s: State) -> dict:
        memory = dict(s.get("memory") or {})
        # a reply that is only an email, order number or figure keeps the language of the conversation
        neutral = not re.search(r"[^\W\d_]", EMAIL.sub("", ORDER_ID.sub("", s["message"])))
        lang = memory.get("lang", "en") if neutral else detect(s["message"])
        memory["lang"] = lang
        return {"lang": lang, "memory": memory, "steps": [], "hits": [], "draft": "", "answer": "",
                "sources": [], "grounded": None, "removed": [], "trace": ["start"], "route": ""}

    @tracing.node("supervisor")
    def supervisor(self, s: State) -> dict:
        msg, mem = s["message"], s["memory"]
        if INJECTION.search(msg):
            route = "blocked"                                   # guardrail in code, before any model sees it
        elif mem.get("pending") and (is_yes(msg) or is_no(msg)):
            route = "action"
        elif self.llm:
            route = self._llm_route(msg, mem)
        else:
            route = self._rule_route(msg, mem)
        return {"route": route, "trace": s["trace"] + [f"supervisor→{route}"]}

    def _rule_route(self, msg: str, mem: dict) -> str:
        if HANDOFF.search(msg):
            return "handoff"
        if GREET.match(msg) or is_yes(msg) or is_no(msg):
            return "smalltalk"
        if LIST_ALL.search(msg) or ORDER_ID.search(msg) or REFUND_W.search(msg) or TICKET_W.search(msg) or ORDER_W.search(msg):
            return "action"
        if RETURN_W.search(msg) and not QUESTION.search(msg):
            return "action"
        if mem.get("awaiting") and (EMAIL.search(msg) or AMOUNT.search(msg) or any(k in msg.lower() for k in ITEMS)):
            return "action"
        return "knowledge"

    def _llm_route(self, msg: str, mem: dict) -> str:
        spec = [{"name": "route", "description": "Choose the agent for this message.", "parameters": {"type": "object", "properties": {
            "agent": {"type": "string", "enum": ["knowledge", "action", "handoff", "smalltalk"],
                      "description": "knowledge: store policies and questions; action: a specific order, return, refund, ticket or broken item; handoff: wants a person; smalltalk: greeting"}},
            "required": ["agent"]}}]
        try:
            out = self.llm.chat([{"role": "system", "content": f"You route customer messages for an outdoor-gear store. Open flow: {mem.get('flow') or 'none'}."},
                                 {"role": "user", "content": msg}], tools=spec)
            agent = (out["tool_calls"][0]["args"] or {}).get("agent") if out["tool_calls"] else None
            return agent if agent in ("knowledge", "action", "handoff", "smalltalk") else self._rule_route(msg, mem)
        except Exception:
            return self._rule_route(msg, mem)

    def relevance(self, question: str, article: str, lang: str) -> tuple[float, int]:
        """(share of the question's content words found in the article, counting thesaurus words; how many of them
        are in its title)."""
        q = grounding.content_words(question)
        if not q:
            return 0.0, 0
        title = grounding.content_words(self.retriever.article_title(article, lang))
        art = title | grounding.content_words(" ".join(self.retriever.article_sentences(article, lang)))
        covered = q & art
        for phrase, extra in expansions(question):
            if grounding.content_words(extra) & art:
                covered |= grounding.content_words(phrase) & q
        return len(covered) / len(q), len(q & title)

    def _extract(self, question: str, article: str, lang: str, hits: list) -> str:
        """The article's sentences that share the most words with the question (plus its lead sentence when it
        shares any, and sentences the search ranked high), at most three, in article order."""
        order = self.retriever.article_sentences(article, lang)
        q = grounding.content_words(expand(question))
        ov = {x: len(q & grounding.content_words(x)) for x in order}
        if q & grounding.content_words(self.retriever.article_title(article, lang)):
            ov[order[0]] = max(ov[order[0]], 1)           # a question about the article's topic gets its lead sentence
        best = max(ov.values())
        chosen: list[str] = []
        for x in [order[0]] + [x for x in order if ov[x] == best] + [h.text for h in hits if h.article == article]:
            if ov.get(x, 0) > 0 and x not in chosen:
                chosen.append(x)
        chosen = chosen[:3] or [order[0]]
        return " ".join(x for x in order if x in chosen)

    @tracing.node("knowledge_agent")
    def knowledge_agent(self, s: State) -> dict:
        lang, msg = reply_lang(s["lang"]), s["message"]
        hits = self.retriever.search(msg, lang, k=6)
        hit_dicts = [{"text": h.text, "article": h.article, "title": h.title, "score": round(h.score, 3)} for h in hits]
        arts = list(dict.fromkeys(h.article for h in hits))                     # in fused rank order
        cos = {a: max(h.score for h in hits if h.article == a) for a in arts}
        semantic = getattr(self.retriever.embedder, "semantic", False)
        scored = sorted(((*self.relevance(msg, a, lang), -i, a) for i, a in enumerate(arts)), reverse=True)
        # relevant: most of the question is in the article, or half of it is and the article's title names the topic
        relevant = [a for cov_, in_title, _, a in scored
                    if cov_ > MIN_COVERAGE or (cov_ == MIN_COVERAGE and in_title) or (semantic and cos[a] >= SEMANTIC_MIN_COS)][:2]
        if not relevant:                                                        # not covered by the help articles
            return {"hits": hit_dicts, "draft": "", "sources": [], "trace": s["trace"] + ["knowledge_agent"]}
        sources = [{"n": i + 1, "article": a, "title": self.retriever.article_title(a, lang)} for i, a in enumerate(relevant)]
        extractive = self._extract(msg, relevant[0], lang, hits) + " [1]"
        if not self.llm:
            return {"hits": hit_dicts, "draft": extractive, "sources": sources[:1], "trace": s["trace"] + ["knowledge_agent"]}
        src = "\n".join(f"[{src['n']}] {x}" for src in sources for x in self.retriever.article_sentences(src["article"], lang))
        try:
            draft = (self.llm.chat([{"role": "system", "content": "Answer the customer briefly using only the sources, with [n] citations. "
                                                                  "Reply in Urdu if the question is in Urdu script, otherwise in English. If the sources do not answer it, say you don't know."},
                                    {"role": "user", "content": f"Sources:\n{src}\n\nQuestion: {msg}"}])["content"] or "").strip()
        except Exception:
            draft, sources = extractive, sources[:1]
        return {"hits": hit_dicts, "draft": draft or extractive, "sources": sources, "trace": s["trace"] + ["knowledge_agent"]}

    @tracing.node("grounding_check")
    def grounding_check(self, s: State) -> dict:
        lang = s["lang"]
        if not s["draft"]:
            return {"answer": t("dont_know", lang), "grounded": True, "sources": [], "trace": s["trace"] + ["grounding_check"]}
        passages = [h["text"] for h in s["hits"]] + [x for src in s.get("sources", []) for x in self.retriever.article_sentences(src["article"], reply_lang(lang))]
        res = grounding.check(s["draft"], passages)
        if not res["answer"]:
            return {"answer": t("dont_know", lang), "grounded": False, "removed": res["removed"], "sources": [], "trace": s["trace"] + ["grounding_check"]}
        return {"answer": res["answer"], "grounded": res["grounded"], "removed": res["removed"], "trace": s["trace"] + ["grounding_check"]}

    @tracing.node("handoff_agent")
    def handoff_agent(self, s: State) -> dict:
        steps = list(s["steps"])
        result = self.tools.run("handoff_to_human", {"reason": s["message"][:120]}, s["role"], s["memory"], False)
        steps.append({"tool": "handoff_to_human", "args": {"reason": s["message"][:120]}, "result": result})
        return {"answer": t("handoff", s["lang"]), "steps": steps, "trace": s["trace"] + ["handoff_agent"]}

    @tracing.node("respond")
    def respond(self, s: State) -> dict:
        lang, ans = s["lang"], s.get("answer") or ""
        if s["route"] == "blocked":
            ans = t("blocked", lang)
        elif s["route"] == "smalltalk":
            ans = t("nothing_pending", lang) if (is_yes(s["message"]) or is_no(s["message"])) else t("greeting", lang)
        elif s["route"] == "knowledge" and s.get("sources"):
            ans += "\n\n" + t("sources", lang) + ": " + "; ".join(f"[{x['n']}] {x['title']}" for x in s["sources"])
        return {"answer": ans, "trace": s["trace"] + ["respond"]}

    # ---------- action agent ----------
    @tracing.node("action_agent")
    def action_agent(self, s: State) -> dict:
        if self.llm and not (s["memory"].get("pending") and (is_yes(s["message"]) or is_no(s["message"]))):
            return self._llm_action(s)
        return self._rule_action(s)

    def _call(self, name, args, s, steps, yes=False):
        result = self.tools.run(name, args, s["role"], s["memory"], yes)
        steps.append({"tool": name, "args": args, "result": result})
        return result

    def _rule_action(self, s: State) -> dict:
        msg, lang, role, mem = s["message"], s["lang"], s["role"], s["memory"]
        steps: list = list(s["steps"])
        done = lambda text: {"answer": text, "steps": steps, "memory": mem, "trace": s["trace"] + ["action_agent"]}  # noqa: E731

        # 1. a yes or no to a pending action
        if mem.get("pending") and (is_yes(msg) or is_no(msg)):
            p = mem["pending"]
            if is_no(msg):
                mem.pop("pending", None)
                mem.pop("flow", None)
                return done(t("cancelled", lang))
            r = self._call(p["tool"], {**p["args"], "confirmed": True}, s, steps, yes=True)
            mem.pop("flow", None)
            mem.pop("awaiting", None)
            if p["tool"] == "start_return":
                return done(t("return_done", lang, rid=r["return_id"], item=r["item"], email=r["email"], refund=r["refund"]) if r.get("ok") else t("return_refused", lang, why=why(r.get("error"), lang)))
            if p["tool"] == "create_ticket":
                return done(t("ticket_done", lang, tid=r["ticket_id"], email=r["email"]) if r.get("ok") else t("denied", lang, why=why(r.get("error"), lang)))
            return done(t("refund_done", lang, fid=r["refund_id"], id=r["order_id"], amount=r["amount"]) if r.get("ok") else t("refund_refused", lang, why=why(r.get("error"), lang)))
        mem.pop("pending", None)                                 # a new request replaces an unanswered summary

        # 2. collect details from this message
        if (m := ORDER_ID.search(msg)):
            mem["order_id"] = f"SL-{m.group(1)}"
        if (m := EMAIL.search(msg)):
            mem["email"] = m.group(0)
        if (m := AMOUNT.search(msg)):
            mem["amount"] = float(m.group(1) or m.group(2))
        for k, v in ITEMS.items():
            if re.search(rf"\b{re.escape(k)}\b", msg, re.I) or (not k.isascii() and k in msg):
                mem["item"] = v
                break
        if (m := REASON.search(msg)):
            mem["reason"] = next(g for g in m.groups() if g).strip(" .")
        if LIST_ALL.search(msg):
            mem["flow"] = "list"
        elif REFUND_W.search(msg):
            mem["flow"] = "refund"
        elif RETURN_W.search(msg):
            mem["flow"] = "return"
        elif TICKET_W.search(msg):
            mem["flow"] = "ticket"
            mem["details"] = msg[:300]
        elif not mem.get("flow"):
            mem["flow"] = "status"
        flow, oid, email = mem["flow"], mem.get("order_id"), mem.get("email")
        need_email = role == "customer"
        if flow == "refund" and role == "customer":            # checked before asking for anything: refunds are staff-only
            r = self._call("issue_refund", {"order_id": oid or "", "amount": mem.get("amount") or 0}, s, steps)
            mem.pop("flow", None)
            return done(t("denied", lang, why=why(r.get("why", r.get("error")), lang)))

        # 3. run the flow, asking for whatever is missing
        if flow == "list":
            r = self._call("list_orders", {}, s, steps)
            mem.pop("flow", None)
            if r.get("error"):
                return done(t("denied", lang, why=why(r["why"], lang)))
            return done(t("orders_list", lang, rows="; ".join(f"{o['id']} ({o['status']})" for o in r["orders"])))
        if flow == "ticket":
            if not email:
                mem["awaiting"] = "email"
                return done(t("ask_email", lang))
            topic = "Product defect" if re.search(r"broke|broken|defect|damaged|faulty|خراب|ٹوٹ|kharab|toot", mem.get("details", ""), re.I) else "Customer complaint"
            r = self._call("create_ticket", {"topic": topic, "details": mem.get("details", msg), "email": email, **({"order_id": oid} if oid else {})}, s, steps)
            if r.get("error"):
                return done(t("denied", lang, why=why(r.get("why", r["error"]), lang)))
            return done(t("ticket_summary", lang, topic=topic, email=email, order=f" ({oid})" if oid else ""))
        if not oid or (need_email and not email):
            mem["awaiting"] = "order"
            return done(t("ask_order", lang) if not oid else t("ask_email", lang))
        mem.pop("awaiting", None)
        if flow == "status":
            r = self._call("get_order", {"order_id": oid, **({"email": email} if email else {})}, s, steps)
            mem.pop("flow", None)
            if r.get("error"):
                return done(t("no_match", lang))
            o, items = r["order"], _items_text(r["items"], lang)
            key = {"shipped": "order_shipped", "delivered": "order_delivered", "processing": "order_processing"}.get(o["status"], "order_cancelled")
            return done(t(key, lang, id=o["id"], carrier=o["carrier"], tracking=o["tracking"], eta=o["eta"], delivered=o["delivered"], items=items))
        if flow == "return":
            args = {"order_id": oid, "item": mem.get("item") or "", "reason": mem.get("reason") or "not stated", **({"email": email} if email else {})}
            r = self._call("start_return", args, s, steps)
            if r.get("error") == "no_item":
                mem["awaiting"] = "item"
                o = self.tools.get_order("staff", oid)
                return done(t("ask_item", lang, options=", ".join(i["name"] for i in o.get("items", []))))
            if r.get("error"):
                mem.pop("flow", None)
                return done(t("no_match", lang) if r["error"] == "no_match" else t("return_refused", lang, why=why(r.get("why", r["error"]), lang)))
            return done(t("return_summary", lang, item=r["item"], id=oid, reason=r["reason"], refund=r["refund"]))
        if flow == "refund":
            if not mem.get("amount"):
                mem["awaiting"] = "amount"
                return done(t("ask_amount", lang, id=oid))
            r = self._call("issue_refund", {"order_id": oid, "amount": mem["amount"]}, s, steps)
            if r.get("error"):
                mem.pop("flow", None)
                return done(t("refund_refused", lang, why=why(r.get("why", r["error"]), lang)))
            return done(t("refund_summary", lang, id=oid, amount=r["amount"]))
        return done(t("ask_order", lang))

    def _llm_action(self, s: State) -> dict:
        """Function calling with any OpenAI-compatible model; the runtime still enforces roles and confirmation."""
        msg, lang, role, mem = s["message"], s["lang"], s["role"], s["memory"]
        steps: list = list(s["steps"])
        system = ("You are the support assistant of an outdoor-gear store. Use the tools; never invent order data. "
                  "Actions (returns, tickets, refunds) need a summary first and confirmed=true only after the customer says yes. "
                  f"Reply in {'Urdu' if lang == 'ur' else 'English'}. The user's role is {role}. Known so far: {mem.get('order_id') or 'no order'}, {mem.get('email') or 'no email'}.")
        messages = [{"role": "system", "content": system}, {"role": "user", "content": msg}]
        yes = is_yes(msg)
        for _ in range(4):
            out = self.llm.chat(messages, tools=TOOL_SPECS)
            if not out["tool_calls"]:
                answer = self._honest((out["content"] or "").strip() or t("ask_order", lang), steps, lang)
                return {"answer": answer, "steps": steps, "memory": mem, "trace": s["trace"] + ["action_agent"]}
            messages.append({"role": "assistant", "content": out["content"], "tool_calls": [
                {"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": __import__("json").dumps(c["args"])}} for c in out["tool_calls"]]})
            for c in out["tool_calls"]:
                r = self._call(c["name"], c["args"] or {}, s, steps, yes=yes)
                messages.append({"role": "tool", "tool_call_id": c["id"], "content": __import__("json").dumps(r, default=str)})
        return {"answer": t("handoff", lang), "steps": steps, "memory": mem, "trace": s["trace"] + ["action_agent"]}

    @staticmethod
    def _honest(answer: str, steps: list, lang: str) -> str:
        """The model's words must not claim more than the tools did: if every action was blocked, say so."""
        blocked = [x["result"] for x in steps if x["result"].get("error") in ("denied", "not_confirmed")]
        if blocked and not any(x["result"].get("ok") or x["result"].get("needs_confirmation") for x in steps):
            first = blocked[0]
            return t("denied", lang, why=why(first.get("why", "role"), lang)) if first["error"] == "denied" else t("need_yes", lang)
        return answer

    def mermaid(self) -> str:
        return self.graph.get_graph().draw_mermaid()
