#!/usr/bin/env python3
"""Show which variables in .env are set, compared with .env.example.

Prints variable NAMES and status only, never values. Safe to run in front of anyone.
Usage: python3 scripts/check_env.py
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LINE = re.compile(r"^([A-Z][A-Z0-9_]*)=(.*)$")
REQUIRED = {
    "GROQ_API_KEY",
    "GEMINI_API_KEY",
    "OPENAQ_API_KEY",
    "SUPABASE_URL",
    "SUPABASE_ANON_KEY",
    "SUPABASE_SERVICE_ROLE_KEY",
    "DATABASE_URL",
    "HEALTH_DATA_ENCRYPTION_KEY",
}


def parse(path: Path) -> dict:
    result = {}
    if not path.exists():
        return result
    for raw in path.read_text(encoding="utf-8").splitlines():
        match = LINE.match(raw.strip())
        if match:
            result[match.group(1)] = bool(match.group(2).strip().strip("\"'"))
    return result


def main() -> int:
    env = parse(ROOT / ".env")
    template = parse(ROOT / ".env.example")
    if not env:
        print("No .env found in the repo root. Copy .env.example to .env and fill it in.")
        return 1

    missing_required = []
    print(f"{'VARIABLE':30} STATUS")
    for name in sorted(set(template) | set(env)):
        is_set = env.get(name, False)
        tag = "  (required)" if name in REQUIRED else ""
        if name not in template:
            tag += "  (missing from .env.example)"
        print(f"{name:30} {'set' if is_set else 'EMPTY'}{tag}")
        if name in REQUIRED and not is_set:
            missing_required.append(name)

    if missing_required:
        print(f"\nMissing required: {', '.join(missing_required)}")
        return 1
    print("\nAll required variables are set.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
