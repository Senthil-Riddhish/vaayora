"""Send the few values Vercel and GitHub need, straight from the env files (never printed).

    python3 -I scripts/deploy/publish_secrets.py vercel API_URL   # frontend build variables
    python3 -I scripts/deploy/publish_secrets.py github API_URL   # daily-job secrets

Vercel gets only browser-safe values: the API address and the Supabase URL + anon key (the
anon key is public by design and protected by Row Level Security). GitHub gets only the API
address and the daily job token. Values travel on stdin, never on the command line.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import envfile as deploy_secrets

FRONTEND = deploy_secrets.ROOT / "frontend"


def _run(args: list[str], value: str, cwd: Path) -> None:
    result = subprocess.run(
        args, input=value, text=True, cwd=cwd, capture_output=True, check=False
    )
    if result.returncode != 0:
        # CLI errors name the variable, never its value; still cut them short.
        raise SystemExit(f"{args[0]} {args[1]} failed: {result.stderr.strip()[:300]}")


def vercel(api_url: str) -> None:
    front = deploy_secrets.frontend()
    back = deploy_secrets.backend()
    values = {
        "VITE_API_BASE_URL": api_url,
        "VITE_SUPABASE_URL": front.get("VITE_SUPABASE_URL")
        or deploy_secrets.require(back, "SUPABASE_URL"),
        "VITE_SUPABASE_ANON_KEY": front.get("VITE_SUPABASE_ANON_KEY")
        or deploy_secrets.require(back, "SUPABASE_ANON_KEY"),
    }
    if front.get("VITE_PRIVACY_CONTACT_EMAIL"):
        values["VITE_PRIVACY_CONTACT_EMAIL"] = front["VITE_PRIVACY_CONTACT_EMAIL"]
    npx = ["npx", "--yes", "vercel@latest"]
    for name, value in values.items():
        # Remove first so re-running replaces the value instead of failing on "already exists".
        subprocess.run(
            [*npx, "env", "rm", name, "production", "--yes"],
            cwd=FRONTEND,
            capture_output=True,
            check=False,
        )
        _run([*npx, "env", "add", name, "production"], value, FRONTEND)
    print("vercel production env set (names only): " + ", ".join(values))


def github(api_url: str) -> None:
    token = deploy_secrets.require(deploy_secrets.backend(), "DAILY_JOB_TOKEN")
    for name, value in {"VAAYORA_API_URL": api_url, "DAILY_JOB_TOKEN": token}.items():
        _run(["gh", "secret", "set", name], value, deploy_secrets.ROOT)
    print("github secrets set (names only): VAAYORA_API_URL, DAILY_JOB_TOKEN")


def main() -> None:
    if len(sys.argv) != 3 or sys.argv[1] not in {"vercel", "github"}:
        raise SystemExit(__doc__)
    api_url = sys.argv[2]
    if not api_url.startswith("https://") or api_url.endswith("/"):
        raise SystemExit(
            "API_URL must look like https://vaayora-api.onrender.com (no slash)"
        )
    vercel(api_url) if sys.argv[1] == "vercel" else github(api_url)


if __name__ == "__main__":
    main()
