"""AI-written explanations for a member's plan page: facts in, checked fields out.

- Facts are built by code from the computed plan, anonymised ("member A", age band, condition
  words; no name, exact age, place or account details) and contain no raw AQI or PM2.5 numbers,
  so the cache key (`plan_hash`) only changes when the advice changes.
- One call to the `health_answer` role (Groq only). JSON answer, every field checked on its
  own: length, unknown numbers or times, banned topics (diagnosis, symptoms, medicines and
  doses, "safe / no risk" promises, brands), language, and no contradiction of the code's
  decisions. A failing field is dropped; the page then shows its rule-based text.
"""

import hashlib
import json
import logging
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.llm.gateway import CallBudget, Gateway
from app.llm.privacy import AGE_BAND_LABEL, Anonymiser, conditions_in_words
from app.models.chat import Language
from app.models.family import Member
from app.models.plan import Day, MemberPlan, RoutineAdvice
from app.models.story import PlanStory, WhyKey
from app.orchestrator.formatter import local_time
from app.orchestrator.responder import LANGUAGE
from app.orchestrator.text import t
from app.orchestrator.validator import has_devanagari, unknown_numbers

logger = logging.getLogger(__name__)

PROMPT = Path(__file__).with_name("prompts") / "plan_story.md"
CAREGIVER_BANDS = frozenset({"0_5", "6_12", "13_17", "60_plus"})
LIMITS = {"brief": 280, "routine": 180, "why": 220, "next_days": 220}
WHY_KEYS: tuple[WhyKey, ...] = ("going_out", "mask", "home", "travel")

KIND_WORDS = {
    "walk": "walk",
    "school": "school",
    "office": "work",
    "travel_out": "travel to work or school",
    "travel_back": "travel home",
    "play": "outdoor play or sport",
    "exercise": "exercise",
}
ACTION_WORDS = {
    "keep": "keep it as usual",
    "take_it_easy": "keep it, but go a little easier",
    "move": "move it to the new time",
    "shorten": "keep it short and light",
    "indoors": "do it indoors today instead",
    "fixed": "can't be moved: follow the mask and travel advice",
    "past": "already over today",
    "unknown": "no forecast for that time yet",
}
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")

# Best effort, both languages. Inhaler: only telling someone to use / change it is banned.
# The app shows its own inhaler line, so AI text never mentions the inhaler at all.
_BANNED = re.compile(
    r"diagnos|prescri|\bdos(?:e|es|age|ing)\b|\bmg\b|\bpuffs?\b|\bcure[sd]?\b|\btreatment"
    r"|medicine|medication|\btablets?\b|\bpills?\b|steroid|salbutamol|albuterol|asthalin"
    r"|levolin|budesonide|formoterol|montelukast|symptom|\bcough|wheez|chest pain|\bfever"
    r"|inhaler|nebuli[sz]|oxygen|short of breath|breathless|\btight(?:ness)?\b|\battacks?\b"
    r"|\bsafe\b|\bno risk\b|risk[- ]free|\bharmless\b|\bbuy\b|\bbrand\b|amazon|flipkart"
    r"|निदान|खुराक|दवा|गोली|इलाज|लक्षण|खांसी|खाँसी|बुखार|पफ|इनहेलर|साँस फूल|सांस फूल"
    r"|घरघराहट|दौरा|सीने में|सुरक्षित (?:है|समय|दिन)|पूरी तरह सुरक्षित|बिल्कुल सुरक्षित"
    r"|कोई (?:खतरा|ख़तरा|जोखिम) नहीं|जोखिम-मुक्त|खरीद",
    re.IGNORECASE,
)
# Encouragement that would contradict "avoid going out" or "do it indoors".
_ENCOURAGE = re.compile(
    r"\b(?:good|great|fine|ok(?:ay)?|safe|perfect|ideal|nice)\s+(?:time|day|moment|window)\b"
    r"|\bgo ahead\b"
    r"|(?<!सबसे )(?:अच्छा|अच्छी|ठीक|सही|सुरक्षित|बढ़िया|उपयुक्त)\s+(?:समय|दिन|हवा)",
    re.IGNORECASE,
)


@lru_cache
def _prompt() -> str:
    return PROMPT.read_text(encoding="utf-8")


def system_prompt(language: Language) -> str:
    name, note = LANGUAGE[language]
    return _prompt().replace("{language}", name).replace("{language_note}", note)


def _span(start: Any, end: Any, offset: int) -> str:
    return f"{local_time(start, offset)}\u2013{local_time(end, offset)}"


def _routine_fact(item: RoutineAdvice, offset: int) -> dict[str, Any]:
    fact: dict[str, Any] = {
        "item": KIND_WORDS[item.kind],
        "usual_time": _span(item.start, item.end, offset),
        "effort": item.effort,
        "risk": t("en", f"risk.{item.risk}") if item.risk else None,
        "decision": ACTION_WORDS[item.action],
    }
    if item.action == "move" and item.move_to is not None:
        fact["new_time"] = _span(item.move_to.start, item.move_to.end, offset)
        if item.keep_short:
            fact["decision"] = "move it to the new time and keep it short"
    if item.travel_mask is not None:
        fact["on_the_way"] = t("en", f"maskAdvice.{item.travel_mask}")
    return fact


def _health(member: Member) -> list[str]:
    health = conditions_in_words(member.conditions)
    if member.reliever_inhaler:
        health.append("uses a reliever inhaler")
    if member.breathless_easily:
        health.append("gets breathless easily on bad air days")
    return health


def _at_home(plan: MemberPlan, offset: int) -> list[str]:
    best, peak = plan.best_window, plan.peak_window
    lines: list[str] = []
    for tip in plan.indoor:
        if tip == "windows_closed_peak" and peak is not None:
            start, end = local_time(peak.start, offset), local_time(peak.end, offset)
            lines.append(t("en", "indoor.windows_closed_peak", start=start, end=end))
        elif tip == "windows_closed_peak":
            lines.append(t("en", "indoor.windows_closed"))
        elif tip == "air_out_in_best_window" and best is not None:
            start, end = local_time(best.start, offset), local_time(best.end, offset)
            lines.append(t("en", "indoor.air_out_in_best_window", start=start, end=end))
        elif tip != "air_out_in_best_window":
            lines.append(t("en", f"indoor.{tip}"))
    return lines


def _next_days(plan: MemberPlan, offset: int) -> list[dict[str, Any]]:
    return [
        {
            "day": WEEKDAYS[d.date.weekday()],
            "risk": t("en", f"risk.{d.max_risk or 'unknown'}"),
            "best_time": _span(d.best_window.start, d.best_window.end, offset)
            if d.best_window
            else None,
            "less_certain": d.less_certain,
        }
        for d in plan.outlook[1:]
    ]


def facts_for(member: Member, plan: MemberPlan, day: Day, offset: int) -> dict[str, Any]:
    """Anonymised, number-light facts for one member's day ("member A" stands for them)."""
    best, peak = plan.best_window, plan.peak_window
    going_out = None
    if plan.outdoor:
        section = "outdoorWindow" if plan.outdoor_scope == "best_window" else "outdoor"
        going_out = t("en", f"{section}.{plan.outdoor}")
    mask = [t("en", f"maskAdvice.{plan.mask}")]
    if plan.mask_upgrade:
        mask.append(t("en", "maskAdvice.upgrade"))
    facts: dict[str, Any] = {
        "person": "member A",
        "age_group": AGE_BAND_LABEL[member.age_band],
        "health_details_shared": _health(member),
        "write_to": "caregiver" if member.age_band in CAREGIVER_BANDS else "person",
        "day": day,
        "highest_risk_for_them": t("en", f"risk.{plan.max_risk or 'unknown'}"),
        "going_out": going_out,
        "best_time_outside": _span(best.start, best.end, offset) if best else None,
        "air_at_best_time": t("en", f"category.{best.category}") if best else None,
        "worst_time": _span(peak.start, peak.end, offset) if peak else None,
        "air_at_worst_time": t("en", f"category.{peak.category}") if peak else None,
        "mask": mask,
        "notes": [t("en", f"note.{n}") for n in plan.notes],
        "at_home": _at_home(plan, offset),
        "routine": [_routine_fact(r, offset) for r in plan.routine],
        "purifier": {
            "bedroom_minutes_to_clean": plan.purifier.minutes_to_clean,
            "size_for_room": plan.purifier.rating,
        }
        if plan.purifier
        else None,
        "travel": t("en", f"option.{plan.low_emission_tip}") if plan.low_emission_tip else None,
        "next_days": _next_days(plan, offset),
    }
    return {k: v for k, v in facts.items() if v not in (None, [], {})}


def plan_blob(facts: dict[str, Any], language: Language) -> bytes:
    """What the cache key is made from: changes only when the advice (or the profile behind
    it) changes. It includes health words, so it is only ever stored as a keyed digest."""
    blob = json.dumps({"language": language, "facts": facts}, sort_keys=True, ensure_ascii=False)
    return blob.encode()


def plan_hash(facts: dict[str, Any], language: Language) -> str:
    """Unkeyed fingerprint, for comparisons in memory only (never stored)."""
    return hashlib.sha256(plan_blob(facts, language)).hexdigest()


def _ok(text: object, limit: int, facts: dict[str, Any], language: Language) -> str | None:
    if not isinstance(text, str):
        return None
    clean = re.sub(r"\s+", " ", text).strip()
    if not clean or len(clean) > limit:
        return None
    if _BANNED.search(clean) or unknown_numbers(clean, facts):
        return None
    if language == "hi" and not has_devanagari(clean):
        return None
    return clean


def _routine_lines(
    raw: dict[str, Any], facts: dict[str, Any], plan: MemberPlan, language: Language
) -> list[str | None]:
    given = raw.get("routine")
    given_lines: list[object] = given if isinstance(given, list) else []
    known: list[dict[str, Any]] = facts.get("routine", [])
    lines: list[str | None] = []
    for index, item in enumerate(plan.routine):
        text = given_lines[index] if index < len(given_lines) else None
        line = _ok(text, LIMITS["routine"], facts, language)
        fact = known[index] if index < len(known) else {}
        new_time = str(fact.get("new_time", ""))[:5]
        if line and item.action == "move" and new_time not in line:
            line = None  # a move must name the new time the code chose
        if line and item.action in ("indoors", "shorten") and _ENCOURAGE.search(line):
            line = None
        lines.append(line)
    return lines


def check(
    raw: dict[str, Any], facts: dict[str, Any], plan: MemberPlan, language: Language
) -> PlanStory:
    """Keep only the fields that pass every check."""
    stay_in = plan.outdoor == "avoid"
    brief = _ok(raw.get("brief"), LIMITS["brief"], facts, language)
    if brief and stay_in and _ENCOURAGE.search(brief):
        brief = None
    lines = _routine_lines(raw, facts, plan, language)
    why: dict[WhyKey, str] = {}
    given_why = raw.get("why")
    why_texts: dict[str, object] = given_why if isinstance(given_why, dict) else {}
    for key in WHY_KEYS:
        text = _ok(why_texts.get(key), LIMITS["why"], facts, language)
        if text and key == "going_out" and stay_in and _ENCOURAGE.search(text):
            text = None
        if text:
            why[key] = text
    next_days = (
        _ok(raw.get("next_days"), LIMITS["next_days"], facts, language)
        if facts.get("next_days")
        else None
    )
    return PlanStory(
        brief=brief,
        routine=lines if any(lines) else [],
        why=why,
        next_days=next_days,
    )


def _parse(text: str) -> dict[str, Any] | None:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if match is None:
        return None
    try:
        data = json.loads(match.group(0))
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


async def write(
    gateway: Gateway,
    *,
    facts: dict[str, Any],
    plan: MemberPlan,
    language: Language,
    nickname: str,
) -> PlanStory | None:
    """One Groq call. None when no model answered or nothing passed the checks."""
    budget = CallBudget(remaining=1)
    messages = [
        {"role": "system", "content": system_prompt(language)},
        {"role": "user", "content": json.dumps({"facts": facts}, ensure_ascii=False)},
    ]
    result = await gateway.complete("health_answer", messages, budget, json_mode=True)
    if result is None:
        return None
    raw = _parse(result.text)
    if raw is None:
        logger.info("story from %s rejected: not JSON", result.model)
        return None
    story = check(raw, facts, plan, language)
    if not (story.brief or story.why or any(story.routine) or story.next_days):
        logger.info("story from %s rejected: no field passed the checks", result.model)
        return None
    names = Anonymiser([nickname])
    return PlanStory(
        brief=names.restore(story.brief) if story.brief else None,
        routine=[names.restore(line) if line else None for line in story.routine],
        why={k: names.restore(v) for k, v in story.why.items()},
        next_days=names.restore(story.next_days) if story.next_days else None,
    )
