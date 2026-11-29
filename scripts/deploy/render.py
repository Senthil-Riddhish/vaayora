"""Small Render API helper (https://api-docs.render.com). Prints names, ids and statuses only.

    python3 -I scripts/deploy/render.py whoami      # account the API key belongs to
    python3 -I scripts/deploy/render.py services    # services in that account
    python3 -I scripts/deploy/render.py create      # create vaayora-api (no secrets sent)
    python3 -I scripts/deploy/render.py env ORIGIN  # send backend secrets (values never shown)
    python3 -I scripts/deploy/render.py deploy      # start a deploy
    python3 -I scripts/deploy/render.py status      # latest deploys of vaayora-api

The settings match render.yaml.
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from typing import Any

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
import envfile as deploy_secrets

API = "https://api.render.com/v1"
SERVICE_NAME = "vaayora-api"
REPO = "https://github.com/Senthil-Riddhish/vaayora"

# Plain settings (not secret) sent at creation and kept on every env push.
PUBLIC_VARS = {
    "PYTHON_VERSION": "3.12",
    "APP_ENV": "production",
    "TRUSTED_PROXY_HOPS": "1",
}
# Secrets copied from .env. Anything not listed (Render key, local-only Ollama URL) stays local.
REQUIRED_SECRETS = (
    "DATABASE_URL",
    "HEALTH_DATA_ENCRYPTION_KEY",
    "SUPABASE_URL",
    "SUPABASE_ANON_KEY",
    "SUPABASE_SERVICE_ROLE_KEY",
    "GROQ_API_KEY",
    "GEMINI_API_KEY",
    "OPENAQ_API_KEY",
    "DAILY_JOB_TOKEN",
)
OPTIONAL_SECRETS = (
    "OPENROUTER_API_KEY",
    "WAQI_TOKEN",
    "NASA_FIRMS_MAP_KEY",
    "DATA_GOV_IN_API_KEY",
)


def call(method: str, path: str, body: Any = None) -> Any:
    key = deploy_secrets.require(deploy_secrets.backend(), "RENDER_API_KEY")
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(
        f"{API}{path}",
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {key}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            text = response.read().decode()
            return json.loads(text) if text else None
    except urllib.error.HTTPError as exc:
        # Render's error body never echoes request values; show only status and its message.
        detail = exc.read().decode()[:300]
        raise SystemExit(
            f"Render API {method} {path}: HTTP {exc.code} {detail}"
        ) from None


def _owner_id() -> str:
    owners = call("GET", "/owners?limit=20")
    return str(owners[0].get("owner", owners[0])["id"])


def _service() -> dict[str, Any] | None:
    for item in call("GET", f"/services?name={SERVICE_NAME}&limit=20"):
        service = item.get("service", item)
        if service.get("name") == SERVICE_NAME:
            return dict(service)
    return None


def _require_service() -> dict[str, Any]:
    service = _service()
    if service is None:
        raise SystemExit(f"{SERVICE_NAME} does not exist yet: run 'create' first")
    return service


def create() -> None:
    existing = _service()
    if existing is not None:
        print(
            f"exists: {SERVICE_NAME} id={existing['id']} url={existing['serviceDetails']['url']}"
        )
        return
    body = {
        "type": "web_service",
        "name": SERVICE_NAME,
        "ownerId": _owner_id(),
        "repo": REPO,
        "branch": "main",
        "rootDir": "backend",
        "autoDeploy": "yes",
        "envVars": [{"key": k, "value": v} for k, v in PUBLIC_VARS.items()],
        "serviceDetails": {
            "runtime": "python",
            "plan": "free",
            "region": "singapore",
            "healthCheckPath": "/health",
            "envSpecificDetails": {
                "buildCommand": "pip install -r requirements.txt",
                "startCommand": "uvicorn app.main:app --host 0.0.0.0 --port $PORT",
            },
        },
    }
    result = call("POST", "/services", body)
    service = result.get("service", result)
    print(
        f"created: {SERVICE_NAME} id={service['id']} url={service['serviceDetails']['url']}"
    )


def push_env(origin: str) -> None:
    if not origin.startswith("https://") or origin.endswith("/"):
        raise SystemExit(
            "give the frontend origin like https://vaayora.vercel.app (no slash)"
        )
    service = _require_service()
    values = deploy_secrets.backend()
    secrets = {name: deploy_secrets.require(values, name) for name in REQUIRED_SECRETS}
    secrets.update(
        {name: values[name] for name in OPTIONAL_SECRETS if values.get(name)}
    )
    env = {**PUBLIC_VARS, "ALLOWED_ORIGINS": origin, **secrets}
    # PUT replaces the whole list, so a removed variable disappears on Render too.
    pairs = [{"key": k, "value": v} for k, v in env.items()]
    call("PUT", f"/services/{service['id']}/env-vars", pairs)
    print("sent (names only): " + ", ".join(sorted(env)))


def deploy() -> None:
    service = _require_service()
    result = call(
        "POST", f"/services/{service['id']}/deploys", {"clearCache": "do_not_clear"}
    )
    print(f"deploy started: id={result.get('id')} status={result.get('status')}")


def status() -> None:
    service = _require_service()
    print(
        f"service: {SERVICE_NAME} url={service['serviceDetails']['url']} "
        f"suspended={service.get('suspended')}"
    )
    for item in call("GET", f"/services/{service['id']}/deploys?limit=3"):
        d = item.get("deploy", item)
        commit = (d.get("commit") or {}).get("id", "")[:7]
        print(
            f"deploy: {d.get('id')} status={d.get('status')} commit={commit} "
            f"finished={d.get('finishedAt')}"
        )


def main() -> None:
    command = sys.argv[1] if len(sys.argv) > 1 else "whoami"
    if command == "whoami":
        for item in call("GET", "/owners?limit=20"):
            owner = item.get("owner", item)
            print(
                f"owner: {owner.get('name')} ({owner.get('type')}) id={owner.get('id')}"
            )
    elif command == "services":
        for item in call("GET", "/services?limit=50"):
            service = item.get("service", item)
            details = service.get("serviceDetails", {})
            print(
                f"service: {service.get('name')} id={service.get('id')} "
                f"type={service.get('type')} url={details.get('url')} "
                f"plan={details.get('plan')} suspended={service.get('suspended')}"
            )
    elif command == "create":
        create()
    elif command == "env":
        push_env(sys.argv[2] if len(sys.argv) > 2 else "")
    elif command == "deploy":
        deploy()
    elif command == "status":
        status()
    else:
        raise SystemExit(f"unknown command: {command}")


if __name__ == "__main__":
    main()
