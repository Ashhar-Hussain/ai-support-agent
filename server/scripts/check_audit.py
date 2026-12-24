"""Fail on any known vulnerability in the locked packages unless it is a reviewed exception.

Usage (as in .github/workflows/supply-chain.yml):
  pip-audit --require-hashes --disable-pip -r server/requirements.lock -f json -o audit.json || true
  python server/scripts/check_audit.py audit.json

Exceptions live in server/audit-exceptions.json, each with the reason it does not reach this
service and the date it was reviewed. An exception prints a warning as soon as a fixed version
exists, so the package can be updated and the exception removed.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

SERVER = Path(__file__).resolve().parents[1]


def main(report_path: str) -> int:
    report_file = Path(report_path)
    if not report_file.exists():
        print("::error::pip-audit wrote no report; see the step log above")
        return 1
    report = json.loads(report_file.read_text())
    exceptions = json.loads((SERVER / "audit-exceptions.json").read_text())["exceptions"]
    allowed = {(e["package"].lower(), e["id"]): e for e in exceptions}

    errors, seen = 0, set()
    for dep in report.get("dependencies", []):
        name = dep.get("name", "").lower()
        for vuln in dep.get("vulns", []):
            ids = [vuln["id"], *vuln.get("aliases", [])]
            match = next(((name, i) for i in ids if (name, i) in allowed), None)
            fixes = ", ".join(vuln.get("fix_versions") or [])
            if match is None:
                errors += 1
                print(f"::error::{name} {dep.get('version')}: {vuln['id']} is not a reviewed exception"
                      + (f" (fixed in {fixes})" if fixes else " (no fixed version yet)"))
                continue
            seen.add(match)
            if fixes:
                print(f"::warning::{name}: {vuln['id']} is fixed in {fixes}; update the lock and remove the exception")
    for key, entry in allowed.items():
        if key not in seen:
            print(f"::notice::{entry['package']} {entry['id']} no longer reported; the exception can go")
    print(f"{len(seen)} reviewed exception(s) still apply, {errors} new vulnerability(ies).")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "audit.json"))
