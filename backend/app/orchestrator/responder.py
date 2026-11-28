"""Word the verified facts with an AI model, then check the answer (number guard, language)
and make sure required safety lines are present. Returns None when no model answered or the
answer failed a check: the caller uses a template.

Only Groq (cleared for health data) sees the user's own (anonymised) words. Gemini and
OpenRouter get a question written by code for the intent, no earlier turns, and the facts.
"""

import json
import logging
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.llm.config import Role
from app.llm.gateway import CallBudget, Gateway
from app.llm.privacy import Anonymiser
from app.models.chat import Intent, Language
from app.orchestrator.text import t
from app.orchestrator.validator import has_devanagari, unknown_numbers

logger = logging.getLogger(__name__)

PROMPTS = Path(__file__).with_name("prompts")
MAX_CHARS = 1200
CANONICAL = frozenset(
    {
        "aqi_now",
        "forecast",
        "explain_why",
        "activity_timing",
        "mask_advice",
        "school_office",
        "indoor_tips",
        "impact_choice",
        "general",
    }
)
LANGUAGE = {
    "en": ("English", "Use simple, everyday English."),
    "hi": (
        "Hindi",
        "Use simple everyday Hindi in Devanagari script. Keep AQI, PM2.5, N95 and times exactly "
        "as written in the facts (24-hour, without adding शाम or बजे). Use the future tense "
        "for forecasts.",
    ),
}


@lru_cache
def _template() -> str:
    return (PROMPTS / "responder.md").read_text(encoding="utf-8")


def system_prompt(language: Language) -> str:
    name, note = LANGUAGE[language]
    return _template().replace("{language}", name).replace("{language_note}", note)


def _clean(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)  # reasoning models
    text = re.sub(r"\*\*|__|^#+\s*", "", text, flags=re.MULTILINE)
    return text.strip()


def required_lines(facts: dict[str, Any], language: Language) -> list[str]:
    """Lines that must reach the user even if the AI leaves them out."""
    lines: list[str] = []
    for person in facts.get("people", []):
        caution = person.get("mask_caution")
        if caution and caution not in lines:
            lines.append(caution)
    if facts.get("air_now", {}).get("is_older_than_2_hours"):
        lines.append(t(language, "chat.stale"))
    if facts.get("day", {}).get("forecast_is_older_than_2_hours"):
        lines.append(t(language, "chat.forecastStale"))
    if facts.get("scope_note"):
        lines.append(facts["scope_note"])
    return lines


def with_required(text: str, facts: dict[str, Any], language: Language) -> str:
    missing = [line for line in required_lines(facts, language) if line not in text]
    return "\n".join([text, *missing]) if missing else text


async def answer(
    gateway: Gateway,
    budget: CallBudget,
    *,
    role: Role,
    language: Language,
    intent: Intent,
    question: str,
    earlier: list[dict[str, str]],
    facts: dict[str, Any],
    anonymiser: Anonymiser,
) -> str | None:
    """`question` and `earlier` must already be anonymised; `facts` use labels, not names."""
    system = {"role": "system", "content": system_prompt(language)}
    trusted = {"question": question, "earlier_turns": earlier[-4:], "facts": facts}
    messages = [system, {"role": "user", "content": json.dumps(trusted, ensure_ascii=False)}]
    untrusted = None
    if role == "answer":
        canonical = t(language, f"chat.canonical.{intent}") if intent in CANONICAL else None
        if canonical is not None:
            safe = {"question": canonical, "earlier_turns": [], "facts": facts}
            untrusted = [system, {"role": "user", "content": json.dumps(safe, ensure_ascii=False)}]
    result = await gateway.complete(role, messages, budget, untrusted_messages=untrusted)
    if result is None:
        return None
    text = _clean(anonymiser.restore(result.text))
    if not text or len(text) > MAX_CHARS:
        logger.info("answer from %s rejected: length", result.model)
        return None
    invented = unknown_numbers(text, facts)
    if invented:
        logger.info("answer from %s rejected: %d unknown number(s)", result.model, len(invented))
        return None
    if language == "hi" and not has_devanagari(text):
        logger.info("answer from %s rejected: not in Hindi", result.model)
        return None
    return with_required(text, facts, language)
