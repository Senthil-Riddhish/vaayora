#!/usr/bin/env python3
"""PreToolUse hook: block shell commands that touch real env files.

A command is blocked when any of its words is a path to an env file
(`.env`, `frontend/.env.local`, `.env.production`, ...). `.env.example` is allowed,
and so is `scripts/check_env.py` (it prints variable names only, never values).
Words that merely contain the text (e.g. a regex like '\\.env$') are not blocked.
Exit code 2 blocks the command and shows the message to Claude.
"""

import json
import re
import shlex
import sys

ENV_BASENAME = re.compile(r"^\.env(\.[\w-]+)?$")
ALLOWED_BASENAMES = {".env.example"}
ALLOWED_COMMANDS = ("scripts/check_env.py",)
REDIRECT_PREFIX = re.compile(r"^\d*(>>|>|<)")


def env_paths(command: str) -> set:
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|()<>")
        lexer.whitespace_split = True
        words = list(lexer)
    except ValueError:
        words = command.split()
    hits = set()
    for word in words:
        word = REDIRECT_PREFIX.sub("", word).rstrip(";,")
        for part in word.split("="):  # e.g. --env-file=.env
            basename = part.rstrip("/").rsplit("/", 1)[-1]
            if ENV_BASENAME.match(basename) and basename not in ALLOWED_BASENAMES:
                hits.add(part)
    return hits


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return 0
    command = (payload.get("tool_input") or {}).get("command", "") or ""

    if any(allowed in command for allowed in ALLOWED_COMMANDS):
        return 0

    hits = env_paths(command)
    if hits:
        print(
            "Blocked: this command touches a secrets file "
            f"({', '.join(sorted(hits))}). Claude must not read or modify env files. "
            "Use `python3 scripts/check_env.py` to see which variables are set, "
            "or ask the user to make the change.",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
