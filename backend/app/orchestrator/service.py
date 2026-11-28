"""The chat pipeline: classify → plan → execute (code) → validate → word (AI or template).

1. Keywords: health / family flags and the intent when recognisable; short common questions
   take the fast path (no AI at all).
2. Guests asking about their family get the sign-in reply (no AI, no personal data).
3. Router (AI, anonymised) only when keywords can't classify → IntentPlan; invalid or
   unavailable → "general".
4. Executor gathers verified data; formatter builds facts, chart and sources by code.
5. Responder words the facts (health → Groq only); number/language checks; else template.
At most 2 AI calls per message (CallBudget). Message text is never logged.
"""

import logging
import re
import time
from dataclasses import dataclass, field
from uuid import UUID

from app.compute.grid import GridCell, from_id, to_cell
from app.db.family import DatabaseUnavailable
from app.llm.gateway import CallBudget, Gateway
from app.llm.privacy import AGE_BAND_LABEL, Anonymiser
from app.models.chat import ChatIn, ChatOut, IntentPlan, Mode
from app.models.family import Member
from app.orchestrator import executor, formatter, keywords, responder, router, templates
from app.orchestrator.text import t
from app.ratelimit import RateLimiter
from app.services.air import AirService
from app.services.family import FamilyService

logger = logging.getLogger(__name__)

DEFAULT_CELL = to_cell(28.6139, 77.2090)  # New Delhi, the app's default place
# All guests together may spend at most this many AI calls a day (about a quarter of Groq's
# free daily requests), so signed-in families keep AI answers. Beyond it: template answers.
GUEST_AI_CALLS_PER_DAY = 200
NO_AI_INTENTS = frozenset({"greeting", "out_of_scope", "purifier"})


@dataclass
class ChatService:
    air: AirService
    family: FamilyService
    gateway: Gateway
    guest_ai: RateLimiter = field(
        default_factory=lambda: RateLimiter(GUEST_AI_CALLS_PER_DAY, 24 * 3600)
    )

    async def _family(self, user_id: UUID | None) -> tuple[list[Member], GridCell | None]:
        if user_id is None:
            return [], None
        try:
            me = await self.family.me(user_id)
            members = await self.family.list_members(user_id)
        except DatabaseUnavailable:
            return [], None  # answer about the air only
        home = from_id(me.home.grid_cell) if me.home else None
        return members, home

    @staticmethod
    def _named_member(message: str, anonymiser: Anonymiser) -> str | None:
        for name, label in anonymiser.labels.items():
            if re.search(rf"(?<!\w){re.escape(name)}(?!\w)", message, re.IGNORECASE):
                return label
        return None

    async def handle(self, body: ChatIn, user_id: UUID | None) -> ChatOut:
        started = time.monotonic()
        language = body.language
        found = keywords.classify(body.message)

        if user_id is None and (found.family or found.intent == "impact_choice"):
            return ChatOut(
                reply=t(language, "chat.signIn"),
                intent=found.intent or "general",
                mode="fast",
                language=language,
                facts={},
                disclaimer=t(language, "disclaimer.text") if found.health else None,
                sign_in_required=True,
            )

        members, home = await self._family(user_id)
        anonymiser = Anonymiser([m.nickname for m in members])
        # Member id -> "member A": one label per member, even when nicknames repeat.
        labels = {str(m.id): anonymiser.by_position[i] for i, m in enumerate(members)}
        budget = CallBudget()
        if user_id is None and not self.guest_ai.allow("guests", cost=budget.remaining):
            budget.remaining = 0  # guests' daily AI share used up: answer from templates
        question = anonymiser.scrub(body.message)
        earlier = [
            {"role": turn.role, "text": anonymiser.scrub(turn.text)} for turn in body.history
        ]

        plan: IntentPlan | None = None
        if found.intent is not None:
            # Keywords recognised the question: no router call, so the answer keeps a spare
            # attempt for the backup provider (2 AI calls at most per message).
            plan = IntentPlan(intent=found.intent, when=found.when)
        else:
            family = [f"{labels[str(m.id)]} ({AGE_BAND_LABEL[m.age_band]})" for m in members]
            plan = await router.route(
                self.gateway,
                budget,
                question=question,
                earlier=[turn["text"] for turn in earlier if turn["role"] == "user"],
                family=family,
            )
            if plan is None:
                plan = IntentPlan(intent=found.intent or "general", when=found.when)
        if found.health and plan.intent not in ("health_concern",) and plan.intent in NO_AI_INTENTS:
            plan = plan.model_copy(update={"intent": "health_concern"})
        if plan.member is None and members:
            plan = plan.model_copy(update={"member": self._named_member(body.message, anonymiser)})
        # "Do you know Sanju?": a question about a family member, not off-topic.
        if plan.member is not None and plan.intent in ("out_of_scope", "general", "greeting"):
            plan = plan.model_copy(update={"intent": "member_info"})

        cell = home or (
            to_cell(body.lat, body.lon) if body.lat is not None and body.lon is not None else None
        )
        data = await executor.gather(
            plan,
            air=self.air,
            cell=cell or DEFAULT_CELL,
            members=members,
            labels=labels,
            sensitive=found.health or plan.intent == "health_concern",
        )
        signed_in = user_id is not None
        facts = formatter.facts_for(data, language, signed_in=signed_in)
        health = found.health or plan.intent == "health_concern" or data.personal
        template = templates.reply(plan.intent, data, language, signed_in=signed_in)

        # "template" (shown as "the AI service was busy") only when an AI answer was tried and
        # failed or was rejected; answers that never need AI are "fast".
        reply, mode = template, "fast"
        if plan.intent not in NO_AI_INTENTS and not found.fast and not data.missing:
            worded = await responder.answer(
                self.gateway,
                budget,
                role="health_answer" if health else "answer",
                language=language,
                intent=plan.intent,
                question=question,
                earlier=earlier,
                facts=facts,
                anonymiser=anonymiser,
            )
            if worded is not None:
                reply, mode = worded, "ai"
            else:
                mode = "template"
        final_mode: Mode = mode  # type: ignore[assignment]
        logger.info(
            "chat intent=%s mode=%s health=%s calls=%s ms=%d",
            plan.intent,
            final_mode,
            health,
            ",".join(budget.calls) or "-",
            (time.monotonic() - started) * 1000,
        )
        return ChatOut(
            reply=reply,
            intent=plan.intent,
            mode=final_mode,
            language=language,
            facts=facts,
            chart=formatter.chart_for(data, language),
            sources=formatter.sources_for(data),
            disclaimer=t(language, "disclaimer.text") if health or data.people else None,
            sign_in_required=False,
        )
