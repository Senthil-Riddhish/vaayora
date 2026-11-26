#!/usr/bin/env python3
"""PreToolUse hook: block shell commands that touch real env files.

Defence in depth; the permission deny list in .claude/settings.json is the main control.
A command is blocked when:
  - any word is a path to an env file (`.env`, `frontend/.env.local`, `.env.production`, ...);
  - any word is a glob (`*?[`) that could match an env file (`.en?`, `.env*`, `frontend/.e*`);
  - it uses command substitution or variable expansion and mentions "env" in any form.
`.env.example` is allowed. `python3 scripts/check_env.py` is allowed only as the WHOLE command
(it prints variable names, never values).
Exit code 2 blocks the command and shows the message to Claude.
"""

import fnmatch
import json
import re
import shlex
import sys

ENV_BASENAME = re.compile(r"^\.env(\.[\w-]+)?$")
ALLOWED_BASENAMES = {".env.example"}
ALLOWED_COMMANDS = {("python3", "scripts/check_env.py")}
GLOB_CHARS = re.compile(r"[*?\[]")
GLOB_PROBES = (".env", ".env.local", ".env.production", ".env.development")
EXPANSION = re.compile(r"\$\(|`|\$\{?[A-Za-z_]")
# ".e" followed by "n" or by a non-letter (".e)nv", ".e;"), or the bare word "env".
NEAR_ENV = re.compile(r"(?i)\.e(?![a-mo-z])|\benv\b")
REDIRECT_PREFIX = re.compile(r"^\d*(>>|>|<)")


def split_words(command: str) -> list[str]:
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|()<>")
        lexer.whitespace_split = True
        return list(lexer)
    except ValueError:
        return command.split()


def env_paths(command: str) -> set[str]:
    hits: set[str] = set()
    for word in split_words(command):
        word = REDIRECT_PREFIX.sub("", word).rstrip(";,")
        for part in word.split("="):  # e.g. --env-file=.env
            basename = part.rstrip("/").rsplit("/", 1)[-1]
            if basename in ALLOWED_BASENAMES:
                continue
            if ENV_BASENAME.match(basename):
                hits.add(part)
            elif (
                GLOB_CHARS.search(basename)
                and basename.startswith(".")
                and any(fnmatch.fnmatchcase(probe, basename) for probe in GLOB_PROBES)
            ):
                hits.add(part)
    if EXPANSION.search(command) and NEAR_ENV.search(command.replace(".env.example", "")):
        hits.add("<expansion near env>")
    return hits


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return 0
    command = (payload.get("tool_input") or {}).get("command", "") or ""

    if tuple(split_words(command)) in ALLOWED_COMMANDS:
        return 0

    hits = env_paths(command)
    if hits:
        print(
            "Blocked: this command may touch a secrets file "
            f"({', '.join(sorted(hits))}). Claude must not read or modify env files. "
            "Use `python3 scripts/check_env.py` to see which variables are set, "
            "or ask the user to make the change.",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
