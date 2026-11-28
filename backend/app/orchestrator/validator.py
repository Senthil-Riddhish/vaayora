"""Checks on an AI answer before it reaches the user.

Number guard: every value in the answer must be one the code computed (CLAUDE.md rule 1).
- Times are checked as whole times: "17:30" must be a time in the facts; it does not pass
  because 17 and 30 each appear somewhere.
- Plain numbers must be values from the facts (times removed first, so "AQI 14" cannot ride
  on "14:00").
- 12-hour times need an am/pm (or सुबह / दोपहर / शाम / रात) marker and must equal a fact
  hour: "8 pm" is fine for 20:00, "8 am" is not.
- Fixed names never count: PM2.5, PM10, N95 / KN95 / FFP2, "60+", "under 6" / "6 साल",
  "2 hours" / "2 घंटे", and 112 only next to call / emergency words.
- Numbers written as words (twenty … thousand, बीस … हज़ार) are rejected.
Anything else means the AI invented or changed a value, so the template answer is used.
"""

import json
import re
from typing import Any

_DV = r"ऀ-ॿ"
_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_NUMBER = re.compile(r"\d+(?:\.\d+)?")
_TIME_24 = re.compile(r"(?<![\d.])(\d{1,2}):(\d{2})(?!\d)")
_FIXED = re.compile(
    r"\bPM\s?2\.5\b|\bPM\s?10\b|\b(?:K?N95|FFP2)\b|\b60\s?\+|\bunder\s6\b|"
    r"\b6\s?(?:साल|वर्ष)|\b2\s?(?:hours?|घंटे)",
    re.IGNORECASE,
)
_EMERGENCY = re.compile(
    r"(?:\b(?:call|dial|ring|phone)\b|emergency|कॉल|आपात)[^\d]{0,25}112\b|\b112\s*(?:पर|par)\b",
    re.IGNORECASE,
)
_NUMBER_WORDS = re.compile(
    r"\b(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand)\b"
    rf"|(?<![{_DV}])(?:बीस|तीस|चालीस|पचास|साठ|सत्तर|अस्सी|नब्बे|सौ|हज़ार|हजार)(?![{_DV}])",
    re.IGNORECASE,
)
_RANGE_EN = re.compile(
    r"\b(\d{1,2})\s*(?:-|\u2013|to)\s*(\d{1,2})\s*(a\.?m\.?|p\.?m\.?)", re.IGNORECASE
)
_CLOCK_EN = re.compile(r"\b(\d{1,2})\s*(a\.?m\.?|p\.?m\.?)", re.IGNORECASE)
_CLOCK_HI = re.compile(r"(सुबह|दोपहर|शाम|रात)\s*(\d{1,2})(?:\s*बजे)?")
_PM_WORDS = {"दोपहर", "शाम", "रात"}


def _normal(number: str) -> str:
    if "." in number:
        number = number.rstrip("0").rstrip(".")
    return number.lstrip("0") or "0"


def _digits(text: str) -> str:
    return text.translate(_DEVANAGARI_DIGITS).replace(",", "")


def _facts_text(facts: dict[str, Any]) -> str:
    return _digits(json.dumps(facts, ensure_ascii=False))


def fact_times(facts: dict[str, Any]) -> set[str]:
    return {f"{int(h) % 24:02d}:{m}" for h, m in _TIME_24.findall(_facts_text(facts))}


def fact_hours(facts: dict[str, Any]) -> set[int]:
    return {int(time[:2]) for time in fact_times(facts) if time.endswith(":00")}


def allowed_numbers(facts: dict[str, Any]) -> set[str]:
    text = _FIXED.sub(" ", _TIME_24.sub(" ", _facts_text(facts)))
    return {_normal(n) for n in _NUMBER.findall(text)}


def _to_24(hour: int, pm: bool) -> int:
    hour %= 12
    return hour + 12 if pm else hour


def unknown_numbers(answer: str, facts: dict[str, Any]) -> set[str]:
    allowed, times, hours = allowed_numbers(facts), fact_times(facts), fact_hours(facts)
    unknown: set[str] = {word.lower() for word in _NUMBER_WORDS.findall(answer)}
    text = _digits(answer)

    def time_24(match: re.Match[str]) -> str:
        value = f"{int(match.group(1)) % 24:02d}:{match.group(2)}"
        if value not in times:
            unknown.add(value)
        return " "

    def clock(hour: str, pm: bool) -> str:
        if _to_24(int(hour), pm) not in hours:
            unknown.add(f"{hour}{'pm' if pm else 'am'}")
        return " "

    def clock_range(match: re.Match[str]) -> str:
        pm = match.group(3).lower().startswith("p")
        clock(match.group(1), pm)
        return clock(match.group(2), pm)

    text = _TIME_24.sub(time_24, text)
    text = _EMERGENCY.sub(" ", text)
    text = _FIXED.sub(" ", text)
    text = _RANGE_EN.sub(clock_range, text)  # "3-5 pm": the marker applies to both ends
    text = _CLOCK_EN.sub(lambda m: clock(m.group(1), m.group(2).lower().startswith("p")), text)
    text = _CLOCK_HI.sub(lambda m: clock(m.group(2), m.group(1) in _PM_WORDS), text)
    unknown |= {_normal(n) for n in _NUMBER.findall(text)} - allowed
    return unknown


def has_devanagari(text: str) -> bool:
    return bool(re.search(rf"[{_DV}]", text))
