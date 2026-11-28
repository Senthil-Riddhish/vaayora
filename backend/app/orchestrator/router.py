"""AI intent router: anonymised question → validated `IntentPlan` (JSON). One call, one retry
on invalid output, then the caller falls back to the keyword matcher."""

import json
from functools import lru_cache
from pathlib import Path

from pydantic import ValidationError

from app.llm.gateway import CallBudget, Gateway
from app.models.chat import IntentPlan

PROMPTS = Path(__file__).with_name("prompts")


@lru_cache
def system_prompt() -> str:
    return (PROMPTS / "router.md").read_text(encoding="utf-8")


def parse(text: str, labels: list[str]) -> IntentPlan | None:
    try:
        raw = json.loads(text)
        plan = IntentPlan.model_validate(raw)
    except (ValueError, ValidationError):
        return None
    if plan.member is not None:
        known = {label.lower(): label for label in labels}
        # The model sometimes copies the whole label ("member A (60+)"): keep the label part.
        member = known.get(plan.member.split("(")[0].strip().lower())
        plan = plan.model_copy(update={"member": member})
    return plan


async def route(
    gateway: Gateway,
    budget: CallBudget,
    *,
    question: str,
    earlier: list[str],
    family: list[str],
) -> IntentPlan | None:
    """`question`, `earlier` and `family` must already be anonymised."""
    payload = {
        "question": question,
        "earlier_user_turns": earlier[-2:],
        "family_labels": family,
    }
    messages = [
        {"role": "system", "content": system_prompt()},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
    ]
    for _ in range(2):  # one retry on invalid JSON
        result = await gateway.complete("route", messages, budget, json_mode=True)
        if result is None:
            return None
        plan = parse(result.text, [label.split(" (")[0] for label in family])
        if plan is not None:
            return plan
    return None
