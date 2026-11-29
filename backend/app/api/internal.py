"""Internal routes for scheduled jobs. Hidden from the API docs and answered with 404 unless the
caller sends the right token, so to everyone else they look like they don't exist."""

import hmac
from typing import Annotated

from fastapi import APIRouter, Header, Request

from app.db.maintenance import MaintenanceRepo
from app.errors import AppError

router = APIRouter(prefix="/internal", include_in_schema=False)


class NotFound(AppError):
    status_code = 404
    code = "not_found"


def _authorised(request: Request, token: str | None) -> bool:
    expected = request.app.state.settings.daily_job_token
    if expected is None or not token:
        return False
    return hmac.compare_digest(token.encode(), expected.get_secret_value().encode())


@router.post("/daily")
async def daily(
    request: Request, x_job_token: Annotated[str | None, Header()] = None
) -> dict[str, int]:
    """Daily clean-up (run by GitHub Actions): old chat, AI explanations, counters, cache."""
    if not _authorised(request, x_job_token):
        raise NotFound("Not found.")
    repo: MaintenanceRepo = request.app.state.maintenance
    return await repo.run()
