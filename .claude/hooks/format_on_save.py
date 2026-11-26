#!/usr/bin/env python3
"""PostToolUse hook: auto-format the file Claude just edited.

Python files   -> ruff check --fix + ruff format (from backend/.venv)
Frontend files -> prettier (from frontend/node_modules)
Silently skips when a tool isn't installed yet. Never blocks (always exits 0).
"""

import json
import os
import subprocess
import sys
from pathlib import Path

PRETTIER_EXT = {".ts", ".tsx", ".js", ".jsx", ".css", ".json", ".html"}


def run(cmd: list) -> None:
    try:
        subprocess.run(cmd, capture_output=True, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired):
        pass


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return 0
    file_path = (payload.get("tool_input") or {}).get("file_path")
    if not file_path:
        return 0

    root = Path(os.environ.get("CLAUDE_PROJECT_DIR", ".")).resolve()
    path = Path(file_path).resolve()
    if not path.exists() or path.name.startswith(".env"):
        return 0

    if path.suffix == ".py" and (root / "backend") in path.parents:
        ruff = root / "backend" / ".venv" / "bin" / "ruff"
        if ruff.exists():
            run([str(ruff), "check", "--fix", "--quiet", str(path)])
            run([str(ruff), "format", "--quiet", str(path)])
    elif path.suffix in PRETTIER_EXT and (root / "frontend") in path.parents:
        prettier = root / "frontend" / "node_modules" / ".bin" / "prettier"
        if prettier.exists():
            run([str(prettier), "--write", "--log-level", "silent", str(path)])
    return 0


if __name__ == "__main__":
    sys.exit(main())
