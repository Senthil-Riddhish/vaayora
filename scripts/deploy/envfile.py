"""Read deployment secrets from the repo-root .env WITHOUT ever printing them.

Used by the deploy helpers in this folder: values go straight from .env to the hosting
provider's API (Render, Vercel, GitHub). Nothing here logs, prints or returns secrets to the
terminal; callers print only names and statuses.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = ROOT / ".env"
FRONTEND_ENV_FILE = ROOT / "frontend" / ".env.local"


def _parse(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, value = line.partition("=")
        name = name.strip().removeprefix("export ").strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        values[name] = value
    return values


def backend() -> dict[str, str]:
    return _parse(ENV_FILE)


def frontend() -> dict[str, str]:
    return _parse(FRONTEND_ENV_FILE)


def require(values: dict[str, str], name: str) -> str:
    value = values.get(name, "")
    if not value:
        raise SystemExit(f"{name} is missing or empty in .env")
    return value
