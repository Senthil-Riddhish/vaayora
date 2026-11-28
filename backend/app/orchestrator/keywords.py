"""Keyword intent matching in English, Hindi and Hinglish. Two jobs:

1. Fast path: short, common questions ("AQI kitna hai?", "हवा कैसी है?", "tomorrow?") are
   answered from code with no AI call at all.
2. Fallback: when the AI router is unavailable or returns something invalid.

Also flags health words (→ health path: Groq only, after anonymising) and family words
(→ guests get the sign-in reply, built by code). Health matching errs on the side of
flagging; privacy does not depend on it (non-health providers never get the user's words).

Devanagari has no \\b word boundaries in the sense we need, so Hindi words use explicit
"no Devanagari letter before" (and, for whole words, "after") guards: दिल must not match
दिल्ली, कल must not match निकल or आजकल, रात must not match गुजरात.
"""

import re
from dataclasses import dataclass

from app.models.chat import Intent, When

_DV = r"ऀ-ॿ"


def _hi(stem: str) -> str:
    """A Hindi word or word start: no Devanagari letter directly before it."""
    return rf"(?<![{_DV}]){stem}"


def _hi_word(word: str) -> str:
    """A whole Hindi word: no Devanagari letter before or after."""
    return rf"(?<![{_DV}]){word}(?![{_DV}])"


def _words(*patterns: str) -> re.Pattern[str]:
    return re.compile("|".join(patterns), re.IGNORECASE)


HEALTH = _words(
    # English
    r"\basthma",
    r"\bcough",
    r"\bbreath",
    r"\bwheez",
    r"\bchest",
    r"\binhaler",
    r"\bcopd\b",
    r"\bheart\b",
    r"\bcardiac",
    r"\bpregnan",
    r"\ballerg",
    r"\bsymptom",
    r"\bsick\b",
    r"\bunwell\b",
    r"\bill\b",
    r"\bdoctor",
    r"\bheadache",
    r"\bdizz",
    r"\blungs?\b",
    r"\bbronch",
    r"\bpneumon",
    r"\bfever",
    r"\beyes?\b",
    r"\bthroat",
    r"\bnose\b",
    r"\bsneez",
    r"\bnebuli[sz]",
    r"\boxygen\b",
    r"\bspo2\b",
    r"\bbp\b",
    r"\bblood pressure",
    r"\bmedicine",
    r"\bmedication",
    r"\bhealth",
    # Hinglish
    r"\bsaans\b",
    r"\bsans\b",
    r"\bdama\b",
    r"\bkhansi",
    r"\bkhaansi",
    r"\bkhasi",
    r"\bbimar",
    r"\bbukhar",
    r"\baankh",
    r"\bjalan",
    r"\bgala\b",
    r"\bseen[ae]\b",
    r"\bchakkar",
    r"\bsar ?dard",
    r"\bdawai",
    r"\bdawa\b",
    # Hindi
    _hi("दमा"),
    _hi("अस्थमा"),
    _hi("खाँस"),
    _hi("खांस"),
    _hi("साँस"),
    _hi("सांस"),
    _hi("सीने"),
    _hi("सीना"),
    _hi("डॉक्टर"),
    _hi("बीमार"),
    _hi("गर्भ"),
    _hi("प्रेगनेंट"),
    _hi("एलर्जी"),
    _hi("दिल(?!्ली)"),
    _hi("हार्ट"),
    _hi("लक्षण"),
    _hi("सिरदर्द"),
    _hi("सिर दर्द"),
    _hi("गले"),
    _hi("गला"),
    _hi("फेफड़"),
    _hi("आँख"),
    _hi("आंख"),
    _hi("जलन"),
    _hi("बुखार"),
    _hi("छींक"),
    _hi_word("नाक"),
    _hi("चक्कर"),
    _hi("दम घुट"),
    _hi("इनहेलर"),
    _hi_word("दवा"),
    _hi("दवाई"),
    _hi("सेहत"),
    _hi("स्वास्थ्य"),
)
FAMILY = _words(
    r"\bmy (?:dad|father|papa|mom|mother|mum|mummy|maa|son|daughter|kid|kids|child|children|"
    r"baby|grand\w*|wife|husband|parents?|family)\b",
    r"\b(?:dadi|dada|nani|nana|beta|beti|bacche|bachche|bacchon|papa|mummy)\b",
    r"\bfamily\b",
    r"\bkids?\b",
    r"\bchildren\b",
    r"\bbaby\b",
    _hi("बच्च"),
    _hi_word("पापा"),
    _hi_word("मम्मी"),
    _hi_word("माँ"),
    _hi_word("दादी"),
    _hi_word("दादा"),
    _hi_word("नानी"),
    _hi_word("नाना"),
    _hi_word("बेटा"),
    _hi_word("बेटी"),
    _hi("परिवार"),
)

RULES: list[tuple[Intent, re.Pattern[str]]] = [
    ("purifier", _words(r"\bpurifier", r"\bcadr\b", _hi("प्यूरीफ़ायर"), _hi("प्यूरीफायर"))),
    ("mask_advice", _words(r"\bmasks?\b", r"\bn95\b", _hi("मास्क"))),
    (
        "school_office",
        _words(
            r"\bschool",
            r"\boffice\b",
            r"\bwork from home\b",
            r"\bwfh\b",
            r"\bcommute",
            r"\bp\.?e\.? class",
            _hi("स्कूल"),
            _hi("ऑफ़िस"),
            _hi("ऑफिस"),
            _hi("दफ़्तर"),
        ),
    ),
    (
        "indoor_tips",
        _words(
            r"\bwindows?\b",
            r"\bindoors?\b",
            r"\binside the house\b",
            r"\bventilat",
            r"\bghar ke andar\b",
            _hi("खिड़की"),
            _hi("घर के अंदर"),
        ),
    ),
    (
        "impact_choice",
        _words(
            r"\bemission",
            r"\bco2\b",
            r"\bco₂",
            r"\bcarbon\b",
            r"\bcarpool",
            r"\bcar pool",
            r"\bmetro\b",
            r"\bgreener\b",
            _hi("उत्सर्जन"),
            _hi("मेट्रो"),
        ),
    ),
    (
        "explain_why",
        _words(
            r"\bwhy\b",
            r"\bkyu+n?\b",
            r"\bkyo+n\b",
            r"\breason\b",
            _hi_word("क्यों"),
            _hi("वजह"),
            _hi("कारण"),
        ),
    ),
    (
        "activity_timing",
        _words(
            r"\bwalks?\b",
            r"\bwalking\b",
            r"\bjog",
            r"\brun(?:ning)?\b",
            r"\bplay\b",
            r"\boutside\b",
            r"\boutdoors?\b",
            r"\bpark\b",
            r"\bcycl",
            r"\bexercise",
            r"\bgo out\b",
            r"\bbest time\b",
            r"\btehal",
            r"\bbahar\b",
            r"\bkhel",
            _hi("टहल"),
            _hi_word("बाहर"),
            _hi("खेल"),
            _hi_word("सैर"),
            _hi("व्यायाम"),
            _hi("निकल"),
        ),
    ),
    (
        "forecast",
        _words(
            r"\btomorrow\b",
            r"\bkal\b",
            r"\btonight\b",
            r"\blater\b",
            r"\bforecast",
            r"\bnext (?:few )?hours\b",
            _hi("अगले कुछ घंटे"),
            _hi("अगले घंटे"),
            _hi_word("कल"),
            _hi("पूर्वानुमान"),
            _hi("आज रात"),
        ),
    ),
    (
        "aqi_now",
        _words(
            r"\baqi\b",
            r"\bair quality\b",
            r"\bpollution\b",
            r"\bsmog\b",
            r"\bhawa\b",
            r"\bhava\b",
            r"\bpm ?2\.?5\b",
            _hi_word("हवा"),
            _hi("प्रदूषण"),
            _hi("धुंध"),
            _hi("स्मॉग"),
        ),
    ),
]
GREETING = _words(
    r"^\s*(?:hi+|hello|hey|namaste|namaskar|good (?:morning|evening|afternoon))\b[\s!.?]*$",
    r"^\s*(?:नमस्ते|नमस्कार|हेलो)[\s!।?]*$",
)
WHEN: list[tuple[When, re.Pattern[str]]] = [
    ("tomorrow", _words(r"\btomorrow\b", r"\bkal\b", _hi_word("कल"))),
    ("night", _words(r"\bnight\b", r"\btonight\b", r"\braat\b", _hi("रात"))),
    ("evening", _words(r"\bevening\b", r"\bshaam\b", r"\bsham\b", _hi("शाम"))),
    ("afternoon", _words(r"\bafternoon\b", r"\bdopahar\b", _hi("दोपहर"))),
    ("morning", _words(r"\bmorning\b", r"\bsubah\b", _hi("सुबह"))),
    ("now", _words(r"\bnow\b", r"\bright now\b", r"\babhi\b", _hi_word("अभी"))),
    ("today", _words(r"\btoday\b", r"\baaj\b", _hi_word("आज"))),
]
FAST_INTENTS = frozenset({"aqi_now", "forecast", "greeting", "purifier"})
FAST_MAX_WORDS = 8


@dataclass(frozen=True)
class KeywordResult:
    intent: Intent | None
    when: When | None
    health: bool
    family: bool
    fast: bool


def _when(text: str) -> When | None:
    found = [w for w, pattern in WHEN if pattern.search(text)]
    if not found:
        return None
    # "today"/"now" next to "tomorrow" (e.g. "aaj ya kal?") means today.
    if "tomorrow" in found and ({"today", "now"} & set(found)):
        found.remove("tomorrow")
    return found[0]


def classify(message: str) -> KeywordResult:
    text = " ".join(message.split())
    health = bool(HEALTH.search(text))
    family = bool(FAMILY.search(text))
    when = _when(text)
    intent: Intent | None
    if GREETING.search(text):
        intent = "greeting"
    elif health:
        intent = "health_concern"
    else:
        intent = next((i for i, pattern in RULES if pattern.search(text)), None)
    if intent == "aqi_now" and when == "tomorrow":
        intent = "forecast"
    if intent == "forecast" and when in ("now", "today"):
        intent = "aqi_now" if when == "now" else intent
    fast = (
        intent in FAST_INTENTS and not health and not family and len(text.split()) <= FAST_MAX_WORDS
    )
    return KeywordResult(intent=intent, when=when, health=health, family=family, fast=fast)
