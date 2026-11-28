"""POST /chat: questions about the air and the family's plans, in English or Hindi.
GET / DELETE /chat/history: today's saved chat (signed in only; deleted the next day).

Login is optional. Guests: air questions only, ~10 messages an hour per IP. Signed in: ~30 an
hour per user. Every fact comes from code; an AI only words it (see app/orchestrator)."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response

from app.api.deps import chat_history, chat_service
from app.auth import MaybeUser, User
from app.models.chat import ChatHistoryOut, ChatIn, ChatOut
from app.orchestrator.service import ChatService
from app.ratelimit import RateLimiter, client_id
from app.services.chat_history import ChatHistoryService

router = APIRouter(tags=["chat"])


@router.post("/chat")
async def chat(
    body: ChatIn,
    request: Request,
    user: MaybeUser,
    service: Annotated[ChatService, Depends(chat_service)],
    history: Annotated[ChatHistoryService, Depends(chat_history)],
) -> ChatOut:
    limiters: dict[str, RateLimiter] = request.app.state.limiters
    if user is None:
        limiters["chat_guest"].check(
            client_id(request, request.app.state.settings.trusted_proxy_hops)
        )
    else:
        limiters["chat_user"].check(str(user.id))
    if user is None or body.local_date is None:
        return await service.handle(body, user.id if user else None)
    await history.start_day(user.id, body.local_date)
    answer = await service.handle(body, user.id)
    saved = await history.save(user.id, body.local_date, body, answer)
    return answer.model_copy(update={"saved": saved})


LocalDate = Annotated[date, Query(description="The user's local date")]


@router.get("/chat/history")
async def history_today(
    user: User,
    local_date: LocalDate,
    history: Annotated[ChatHistoryService, Depends(chat_history)],
) -> ChatHistoryOut:
    """Today's saved chat; earlier days are deleted on the way."""
    return await history.today(user.id, local_date)


@router.delete("/chat/history", status_code=204)
async def clear_history(
    user: User,
    local_date: LocalDate,
    history: Annotated[ChatHistoryService, Depends(chat_history)],
) -> Response:
    """ "Clear chat": deletes today's saved messages."""
    await history.clear(user.id, local_date)
    return Response(status_code=204)
