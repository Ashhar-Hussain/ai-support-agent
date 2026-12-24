"""Check the lock files before anything is installed from them.

- every package named in requirements.txt (and requirements-dev.txt) is pinned in its lock file;
- every pinned package has at least one sha256 hash, so pip and Docker install exactly those files;
- the dev lock pins the same version of every runtime package as requirements.lock.

Run: python server/scripts/check_lock.py   (exit code 1 on any problem)
Update the locks after changing requirements.txt:
  uv pip compile requirements.txt --universal --python-version 3.12 --generate-hashes \
      --no-header --annotation-style line -o requirements.lock
  (and the same for requirements-dev.txt -> requirements-dev.lock)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

SERVER = Path(__file__).resolve().parents[1]
NAME = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)")


def canon(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def top_level(path: Path) -> set[str]:
    names: set[str] = set()
    for line in path.read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if line.startswith("-r "):
            names |= top_level(path.parent / line[3:].strip())
        elif line and not line.startswith("-"):
            match = NAME.match(line)
            if match:
                names.add(canon(match.group(1)))
    return names


def pins(path: Path, problems: list[str]) -> dict[str, set[str]]:
    """Map each package to its pinned versions (a universal lock can pin one per platform)."""
    found: dict[str, set[str]] = {}
    current, hashes = None, 0

    def close() -> None:
        if current and hashes == 0:
            problems.append(f"{path.name}: {current} has no --hash")

    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if raw[0] not in " \t":
            close()
            spec = line.rstrip("\\").split(";", 1)[0].strip()
            if "==" not in spec:
                problems.append(f"{path.name}: not pinned with ==: {spec}")
                current, hashes = None, 0
                continue
            name, version = spec.split("==", 1)
            current, hashes = canon(name.split("[", 1)[0]), 0
            found.setdefault(current, set()).add(version.strip())
        elif line.startswith("--hash=sha256:"):
            hashes += 1
    close()
    return found


def main() -> int:
    problems: list[str] = []
    runtime = pins(SERVER / "requirements.lock", problems)
    dev = pins(SERVER / "requirements-dev.lock", problems)
    for req, lock, name in (("requirements.txt", runtime, "requirements.lock"),
                            ("requirements-dev.txt", dev, "requirements-dev.lock")):
        for package in sorted(top_level(SERVER / req) - set(lock)):
            problems.append(f"{name}: {package} from {req} is missing; run uv pip compile again")
    for package, versions in sorted(runtime.items()):
        if dev.get(package) != versions:
            problems.append(f"{package}: requirements.lock pins {sorted(versions)}, "
                            f"requirements-dev.lock pins {sorted(dev.get(package, []))}")
    for problem in problems:
        print(f"::error::{problem}")
    if problems:
        return 1
    print(f"OK: {len(runtime)} runtime and {len(dev)} dev packages pinned with hashes; the two locks agree.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
