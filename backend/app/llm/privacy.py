"""Anonymise everything before any cloud AI call; restore names in the answer afterwards.

- Family nicknames → "member A", "member B", … (longest names first, any letter case).
- Exact ages ("my 67 year old dad", "67 साल") → age band ("60+").
- Coordinates (also short "28.6, 77.2" pairs), 6-digit PIN codes, phone numbers, e-mail
  addresses and address phrases ("house 45", "sector 21", "मकान 12") → placeholders.
  Free-text addresses are best effort; the app itself only ever sends grid cells.
- Health conditions → general words ("a lung condition"), only in health prompts (Groq only).
The AI is asked to keep the labels exactly; `restore` maps them back to the nicknames.
"""

import re
import string
from collections.abc import Sequence

AGE_BAND_LABEL = {
    "0_5": "under 6",
    "6_12": "6-12",
    "13_17": "13-17",
    "18_59": "18-59",
    "60_plus": "60+",
}
CONDITION_WORDS = {
    "asthma": "a lung condition (asthma)",
    "copd": "a long-term lung condition",
    "heart": "a heart condition",
    "pregnant": "pregnancy",
    "allergies": "nose or eye allergies",
}

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE = re.compile(r"(?<!\d)\+?\d[\d\s-]{8,}\d(?!\d)")
_COORD_PAIR = re.compile(r"-?\d{1,3}\.\d+\s*,\s*-?\d{1,3}\.\d+")
_COORD = re.compile(r"-?\d{1,3}\.\d{3,}")
_ADDRESS = re.compile(
    r"\b(?:house|flat|h\.?\s?no|plot|sector|block|gali|lane|street|road|apartment|apt)\.?\s*"
    r"(?:no\.?|number|#)?\s*[-:#]?\s*\d+[a-z]?\b"
    r"|(?:मकान|सेक्टर|गली|फ़्लैट|फ्लैट|प्लॉट|ब्लॉक)\s*(?:नंबर|नं\.?)?\s*\d+",
    re.IGNORECASE,
)
# Name edges: letters (Latin or Devanagari, incl. vowel signs) may not touch a nickname;
# digits, "_" and punctuation may ("Dad2", "Ravi_2"). Honorifics are part of the name.
_LETTER = r"A-Za-z\u0900-\u097F"
_PIN = re.compile(r"(?<!\d)\d{6}(?!\d)")
_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_AGE = re.compile(
    r"(?<![\d.])(\d{1,3})\s*-?\s*"
    r"(?:years?|yrs?|y/o|yo|saal|sal|baras|साल|वर्ष|बरस)"
    r"(?:\s*(?:old|ka|ki|ke|के|का|की))?",
    re.IGNORECASE,
)
_AGED = re.compile(r"\b(?:aged|age)\s+(\d{1,3})\b", re.IGNORECASE)


def age_band(age: int) -> str:
    if age < 6:
        return AGE_BAND_LABEL["0_5"]
    if age <= 12:
        return AGE_BAND_LABEL["6_12"]
    if age <= 17:
        return AGE_BAND_LABEL["13_17"]
    if age <= 59:
        return AGE_BAND_LABEL["18_59"]
    return AGE_BAND_LABEL["60_plus"]


def _age_words(match: re.Match[str]) -> str:
    return f"aged {age_band(int(match.group(1)))}"


def scrub_text(text: str) -> str:
    """Remove contact details, exact places and exact ages from free text."""
    text = text.translate(_DEVANAGARI_DIGITS)
    text = _EMAIL.sub("[email]", text)
    text = _COORD_PAIR.sub("[location]", text)
    text = _COORD.sub("[location]", text)
    text = _ADDRESS.sub("[address]", text)
    text = _PHONE.sub("[phone]", text)
    text = _PIN.sub("[area]", text)
    text = _AGED.sub(_age_words, text)
    return _AGE.sub(_age_words, text)


class Anonymiser:
    """Maps the family's nicknames to stable labels for one request.

    Labels follow the order of `nicknames` (one per member, even when two members share a
    nickname): `by_position[i]` is the label of the i-th member.
    """

    def __init__(self, nicknames: Sequence[str]) -> None:
        letters = string.ascii_uppercase
        self.by_position: list[str] = [
            f"member {letters[i]}" if i < 26 else f"member {letters[i // 26 - 1]}{letters[i % 26]}"
            for i in range(len(nicknames))
        ]
        self._name_of: dict[str, str] = {}  # label (lower case) -> nickname
        self.labels: dict[str, str] = {}  # nickname -> first label (for scrubbing text)
        for name, label in zip(nicknames, self.by_position, strict=True):
            clean = name.strip()
            self._name_of[label.lower()] = clean
            if clean and clean.lower() not in {n.lower() for n in self.labels}:
                self.labels[clean] = label
        # Longest first, so "Dadi" is replaced before "Dad".
        ordered = sorted(self.labels, key=len, reverse=True)
        self._names = (
            re.compile(
                "|".join(
                    rf"(?<![{_LETTER}]){re.escape(n)}(?:-?ji|जी)?(?![{_LETTER}])" for n in ordered
                ),
                re.IGNORECASE,
            )
            if ordered
            else None
        )
        self._labels = re.compile(r"(?:member|सदस्य)\s+([A-Z]{1,2})(?![A-Za-z])", re.IGNORECASE)

    def label(self, text: str) -> str | None:
        """The label for a nickname as written in text (with or without "ji")."""
        clean = re.sub(r"(?:-?ji|जी)$", "", text.strip(), flags=re.IGNORECASE)
        for name, label in self.labels.items():
            if name.lower() in (clean.lower(), text.strip().lower()):
                return label
        return None

    def name_for(self, label: str) -> str | None:
        return self._name_of.get(label.strip().lower())

    def scrub(self, text: str) -> str:
        if self._names is not None:
            text = self._names.sub(lambda m: self.label(m.group(0)) or m.group(0), text)
        return scrub_text(text)

    def restore(self, text: str) -> str:
        def back(match: re.Match[str]) -> str:
            name = self._name_of.get(f"member {match.group(1).upper()}".lower())
            return name if name is not None else match.group(0)

        return self._labels.sub(back, text)


def conditions_in_words(conditions: Sequence[str]) -> list[str]:
    return sorted({CONDITION_WORDS[c] for c in conditions if c in CONDITION_WORDS})
