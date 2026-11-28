"""Today's chat for signed-in users: saved encrypted, deleted once the date changes.

- Saved only with current privacy consent (the notice says today's chat is kept).
- On every chat request the user's earlier days are deleted; at start-up and at most once an
  hour, anything older than 48 hours is deleted for everyone (users who never come back); reads
  never return anything older than 48 hours. The daily scheduled job (P10) purges too.
- Health conditions are stripped from saved answers; turning health details off or removing a
  family member deletes the saved chat.
- Saving is best effort: a failure never blocks the answer.
"""

import logging
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Any
from uuid import UUID

from pydantic import ValidationError

from app.crypto import HealthCipher, HealthStorageUnavailable
from app.db.chat import ChatRepo
from app.db.family import DatabaseUnavailable
from app.models.chat import ChatHistoryMessage, ChatHistoryOut, ChatIn, ChatOut
from app.services.family import FamilyService
from app.services.plans import check_local_date

logger = logging.getLogger(__name__)

KIND = "chat"
PURGE_EVERY_S = 3600.0


def _without_health(answer: ChatOut) -> dict[str, Any]:
    """The answer as saved: decrypted health conditions are never copied into the chat store
    (they stay only in member_health, which consent controls)."""
    data = answer.model_dump(mode="json", exclude={"saved"})
    for person in data.get("facts", {}).get("people", []):
        if isinstance(person, dict):
            person.pop("health", None)
    return data


@dataclass
class ChatHistoryService:
    repo: ChatRepo
    cipher: HealthCipher
    family: FamilyService
    clock: Callable[[], float] = time.monotonic
    _last_purge: float | None = field(default=None)

    async def purge_expired(self) -> None:
        now = self.clock()
        if self._last_purge is not None and now - self._last_purge < PURGE_EVERY_S:
            return
        self._last_purge = now
        try:
            removed = await self.repo.delete_expired()
        except DatabaseUnavailable:
            return
        if removed:
            logger.info("chat clean-up removed %d expired message(s)", removed)

    async def start_day(self, user_id: UUID, local_date: date) -> None:
        """Before answering: drop the user's earlier days (and expired chats, hourly)."""
        check_local_date(local_date)
        try:
            await self.repo.delete_before(user_id, local_date)
        except DatabaseUnavailable:
            logger.warning("chat history clean-up skipped: database unavailable")
        await self.purge_expired()

    async def _consented(self, user_id: UUID) -> bool:
        me = await self.family.me(user_id)
        return me.consent is not None and me.consent.is_current

    async def save(self, user_id: UUID, local_date: date, body: ChatIn, answer: ChatOut) -> bool:
        try:
            if not self.cipher.available or not await self._consented(user_id):
                return False
            question: dict[str, Any] = {"text": body.message}
            reply: dict[str, Any] = {"answer": _without_health(answer)}
            rows: list[tuple[UUID, str, str, bytes]] = [
                (
                    uuid.uuid4(),
                    "user",
                    body.language,
                    self.cipher.encrypt_record(KIND, user_id, question),
                ),
                (
                    uuid.uuid4(),
                    "assistant",
                    answer.language,
                    self.cipher.encrypt_record(KIND, user_id, reply),
                ),
            ]
            return await self.repo.add_messages(user_id, local_date, rows)
        except (DatabaseUnavailable, HealthStorageUnavailable):
            logger.warning("chat message not saved: storage unavailable")
            return False

    async def today(self, user_id: UUID, local_date: date) -> ChatHistoryOut:
        await self.start_day(user_id, local_date)
        messages: list[ChatHistoryMessage] = []
        for row in await self.repo.messages_on(user_id, local_date):
            try:
                payload = self.cipher.decrypt_record(KIND, user_id, row["body_enc"])
            except HealthStorageUnavailable:
                continue  # unreadable row (e.g. key rotated): skip it, never fail the page
            try:
                if row["role"] == "user":
                    text, answer = str(payload["text"]), None
                else:
                    answer = ChatOut.model_validate(payload["answer"])
                    text = answer.reply
            except (KeyError, ValidationError):
                continue  # an older or damaged record: skip it, never fail the page
            messages.append(
                ChatHistoryMessage(
                    id=row["id"],
                    role=row["role"],
                    language=row["language"],
                    text=text,
                    answer=answer,
                    created_at=row["created_at"],
                )
            )
        return ChatHistoryOut(local_date=local_date, messages=messages)

    async def clear(self, user_id: UUID, local_date: date) -> None:
        check_local_date(local_date)
        await self.repo.delete_all_for(user_id)
