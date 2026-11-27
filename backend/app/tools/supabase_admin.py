"""Supabase Auth admin API (server only): delete a login.

Uses the service-role key, which never leaves the backend and is never logged. A login that is
already gone (404 "user_not_found") counts as deleted, so retrying an account deletion is safe.
"""

import logging
from uuid import UUID

import httpx

from app.tools.base import DEFAULT_RETRY, DEFAULT_TIMEOUT, RetryPolicy, ToolError, ToolUnavailable

logger = logging.getLogger(__name__)

TOOL = "supabase_admin"


def _user_not_found(response: httpx.Response) -> bool:
    """A 404 only means "already deleted" when Supabase Auth says so (not a wrong URL)."""
    try:
        body = response.json()
    except ValueError:
        return False
    return isinstance(body, dict) and (
        body.get("error_code") == "user_not_found" or body.get("msg") == "User not found"
    )


async def delete_user(
    client: httpx.AsyncClient,
    supabase_url: str,
    service_key: str,
    user_id: UUID,
    retry: RetryPolicy = DEFAULT_RETRY,
) -> None:
    url = f"{supabase_url.rstrip('/')}/auth/v1/admin/users/{user_id}"
    headers = {"apikey": service_key, "Authorization": f"Bearer {service_key}"}
    last_reason = "no attempt made"
    for attempt in range(1, retry.attempts + 1):
        try:
            response = await client.delete(url, headers=headers, timeout=DEFAULT_TIMEOUT)
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            last_reason = type(exc).__name__
        else:
            status = response.status_code
            if status < 300 or (status == 404 and _user_not_found(response)):
                return
            if status != 429 and status < 500:
                raise ToolError(TOOL, f"HTTP {status}")
            last_reason = f"HTTP {status}"
        if attempt < retry.attempts:
            await retry.sleep(retry.base_delay_s * 2 ** (attempt - 1))
    logger.warning("%s unavailable after %d attempts: %s", TOOL, retry.attempts, last_reason)
    raise ToolUnavailable(TOOL, last_reason)
