"""AI-written explanations for a member's plan page.

Flow: the setting is on → compute the plan (code) → anonymised facts → saved story with the
same advice hash? return it → otherwise one Groq call (`health_answer` role), checked field by
field → saved encrypted for the day. Never called for the Dashboard: only when someone opens
a member's full plan. With the AI off, busy or rejected, the page shows the plan's own text.
"""

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from uuid import UUID

from app.crypto import HealthCipher, HealthStorageUnavailable
from app.db.stories import StoryRepo
from app.llm.gateway import Gateway
from app.models.chat import Language
from app.models.plan import Day
from app.models.story import PlanStory, StoryResponse
from app.orchestrator import story as writer
from app.services.plans import PlanService

logger = logging.getLogger(__name__)

PURGE_EVERY_S = 3600.0
RECORD_KIND = "plan_story"
# AI calls for plan stories per account per day (saved stories are free).
DAILY_STORY_CALLS = 20
# Stories stop when Groq's daily quota is this full, so health questions in chat keep working.
RESERVE_FOR_CHAT = 0.7


@dataclass
class StoryService:
    plans: PlanService
    gateway: Gateway
    repo: StoryRepo
    cipher: HealthCipher
    clock: Callable[[], float] = time.monotonic
    _last_purge: float | None = field(default=None)

    async def purge_expired(self) -> None:
        now = self.clock()
        if self._last_purge is not None and now - self._last_purge < PURGE_EVERY_S:
            return
        self._last_purge = now
        removed = await self.repo.delete_expired()
        if removed:
            logger.info("removed %d expired plan stories", removed)

    async def story(
        self, user_id: UUID, member_id: UUID, day: Day, language: Language
    ) -> StoryResponse:
        await self._purge_quietly()
        family = self.plans.family
        # Read before the member: any edit after this point stops this story being saved.
        version = await self.repo.member_version(user_id, member_id)
        member = await family.get_member(user_id, member_id)  # 404 if not theirs
        me = await family.me(user_id)
        if not me.ai_explanations:
            return StoryResponse(day=day, date=None, language=language, source="off")
        response = await self.plans.member_plan(user_id, member_id, day)
        plan = response.plan
        facts = writer.facts_for(member, plan, day, response.utc_offset_seconds)
        blob = writer.plan_blob(facts, language)
        digest = (
            self.cipher.digest(RECORD_KIND, blob)
            if self.cipher.available
            else writer.plan_hash(facts, language)  # never stored without the key
        )

        saved = await self._saved(user_id, member_id, plan.date, language, digest)
        if saved is not None:
            return StoryResponse(
                day=day, date=plan.date, language=language, source="ai", story=saved
            )

        unavailable = StoryResponse(
            day=day, date=plan.date, language=language, source="unavailable"
        )
        if not await self._groq_has_room():
            return unavailable
        if not await self.repo.take_call(user_id, datetime.now(UTC).date(), DAILY_STORY_CALLS):
            return unavailable
        written = await writer.write(
            self.gateway, facts=facts, plan=plan, language=language, nickname=member.nickname
        )
        if written is None:
            return unavailable
        await self._save(
            user_id,
            member_id,
            plan.date,
            language,
            digest,
            written,
            version=version,
            uses_health=bool(facts.get("health_details_shared")),
        )
        return StoryResponse(day=day, date=plan.date, language=language, source="ai", story=written)

    async def _groq_has_room(self) -> bool:
        quota = self.gateway.quota
        for name in self.gateway.config.roles.get("health_answer", []):
            if await quota.used_share(name) < RESERVE_FOR_CHAT:
                return True
        return False

    async def _saved(
        self, user_id: UUID, member_id: UUID, day: date, language: str, digest: str
    ) -> PlanStory | None:
        if not self.cipher.available:
            return None
        found = await self.repo.get(user_id, member_id, day, language)
        if found is None or found[0] != digest:
            return None
        try:
            payload = self.cipher.decrypt_record(RECORD_KIND, member_id, found[1])
            return PlanStory.model_validate(payload)
        except (HealthStorageUnavailable, ValueError):
            logger.warning("a saved plan story could not be read; writing a new one")
            return None

    async def _save(
        self,
        user_id: UUID,
        member_id: UUID,
        day: date,
        language: str,
        digest: str,
        story: PlanStory,
        *,
        version: datetime | None,
        uses_health: bool,
    ) -> None:
        if not self.cipher.available:
            return  # nothing is stored unencrypted; the story is still shown this time
        enc = self.cipher.encrypt_record(RECORD_KIND, member_id, story.model_dump(mode="json"))
        saved = await self.repo.put(
            user_id,
            member_id,
            day,
            language,
            digest,
            enc,
            member_version=version,
            uses_health=uses_health,
        )
        if not saved:
            logger.info("plan story not saved: the profile or settings changed meanwhile")

    async def _purge_quietly(self) -> None:
        try:
            await self.purge_expired()
        except Exception as exc:  # a clean-up must never break the page
            logger.warning("plan story clean-up skipped: %s", type(exc).__name__)
