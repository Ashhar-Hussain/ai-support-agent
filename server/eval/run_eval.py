"""Scores the agent on eval/cases.json with each vector store (FAISS, ChromaDB, LlamaIndex). Usage: python -m eval.run_eval [--check]"""
from __future__ import annotations

import json
import statistics
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agent_service.graph import SupportAgent  # noqa: E402


def outcome(step):
    r = step["result"]
    if r.get("ok") or "orders" in r or "order" in r:
        return f"{step['tool']}:ok"
    if r.get("needs_confirmation"):
        return f"{step['tool']}:summary"
    if r.get("error") == "denied":
        return f"{step['tool']}:denied:{r.get('why')}"
    return f"{step['tool']}:{r.get('error')}"


def run(store: str, cases: list) -> dict:
    by_cat, fails, ms, routes = defaultdict(lambda: [0, 0]), [], [], [0, 0]
    for n, case in enumerate(cases):
        agent = SupportAgent(store=store, today=date(2026, 12, 18), use_env_llm=False)      # fresh data per conversation
        for turn in case["turns"]:
            r = agent.chat(f"case-{n}", turn["msg"], role=case.get("role", "customer"))
            ms.append(r["ms"])
            ok_route = r["route"] == turn["route"]
            ok_text = all(c in r["reply"] for c in turn.get("contains", []))
            ok_tools = "tools" not in turn or [outcome(s) for s in r["steps"]] == turn["tools"]
            routes[0] += ok_route
            routes[1] += 1
            by_cat[case["cat"]][1] += 1
            if ok_route and ok_text and ok_tools:
                by_cat[case["cat"]][0] += 1
            else:
                fails.append({"case": n, "msg": turn["msg"], "route": r["route"], "reply": r["reply"][:160], "tools": [outcome(s) for s in r["steps"]]})
    total = [sum(v[0] for v in by_cat.values()), sum(v[1] for v in by_cat.values())]
    return {"store": store, "turns_passed": f"{total[0]}/{total[1]}", "routing_accuracy": round(routes[0] / routes[1], 3),
            "by_category": {k: f"{v[0]}/{v[1]}" for k, v in sorted(by_cat.items())},
            "median_ms_per_turn": round(statistics.median(ms), 1), "failures": fails}


if __name__ == "__main__":
    cases = json.loads((ROOT / "eval" / "cases.json").read_text(encoding="utf-8"))
    results = {"conversations": len(cases), "runs": [run(s, cases) for s in ("faiss", "chroma", "llamaindex")]}
    (ROOT / "eval" / "results.json").write_text(json.dumps(results, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for r in results["runs"]:
        print(json.dumps({k: v for k, v in r.items() if k != "failures"}, ensure_ascii=False))
        for f in r["failures"]:
            print("  FAIL", json.dumps(f, ensure_ascii=False))
    if "--check" in sys.argv and any(r["failures"] for r in results["runs"]):
        sys.exit(1)
