"""Per-member hourly risk from the AQI category, following CPCB's health statements.

CPCB National AQI health impacts by category:
  Good: minimal impact · Satisfactory: minor breathing discomfort to sensitive people ·
  Moderate: breathing discomfort to people with lung disease such as asthma, and discomfort to
  people with heart disease, children and older adults · Poor: breathing discomfort to most
  people on prolonged exposure · Very poor: respiratory illness on prolonged exposure ·
  Severe: affects healthy people and seriously impacts those with existing diseases.

Sensitivity groups (from the statements above; no diagnosis, only the profile the family gave):
  higher  — children under 13, adults 60+, asthma, COPD, heart disease, pregnancy
  raised  — teenagers 13-17, nose/eye allergies
  typical — everyone else
"""

from collections.abc import Iterable, Sequence

from app.models.air import Category, HourlyAqi
from app.models.plan import HourlyRisk, RiskLevel, Sensitivity

HIGHER_AGE_BANDS = frozenset({"0_5", "6_12", "60_plus"})
RAISED_AGE_BANDS = frozenset({"13_17"})
HIGHER_CONDITIONS = frozenset({"asthma", "copd", "heart", "pregnant"})
RAISED_CONDITIONS = frozenset({"allergies"})

RISK_ORDER: tuple[RiskLevel, ...] = ("low", "moderate", "high", "very_high")

RISK_TABLE: dict[Sensitivity, dict[Category, RiskLevel]] = {
    "typical": {
        "good": "low",
        "satisfactory": "low",
        "moderate": "low",
        "poor": "moderate",
        "very_poor": "high",
        "severe": "very_high",
    },
    "raised": {
        "good": "low",
        "satisfactory": "low",
        "moderate": "moderate",
        "poor": "high",
        "very_poor": "high",
        "severe": "very_high",
    },
    "higher": {
        "good": "low",
        "satisfactory": "moderate",
        "moderate": "high",
        "poor": "very_high",
        "very_poor": "very_high",
        "severe": "very_high",
    },
}


def sensitivity(age_band: str, conditions: Sequence[str]) -> Sensitivity:
    """Conditions count only when the family chose to share them (health consent)."""
    if age_band in HIGHER_AGE_BANDS or HIGHER_CONDITIONS.intersection(conditions):
        return "higher"
    if age_band in RAISED_AGE_BANDS or RAISED_CONDITIONS.intersection(conditions):
        return "raised"
    return "typical"


def risk_level(category: Category | None, group: Sensitivity) -> RiskLevel | None:
    return None if category is None else RISK_TABLE[group][category]


def hourly_risk(hours: Iterable[HourlyAqi], group: Sensitivity) -> list[HourlyRisk]:
    return [
        HourlyRisk(time=h.time, aqi=h.aqi, category=h.category, risk=risk_level(h.category, group))
        for h in hours
    ]


def worst(levels: Iterable[RiskLevel | None]) -> RiskLevel | None:
    known = [level for level in levels if level is not None]
    return max(known, key=RISK_ORDER.index) if known else None


def at_least(level: RiskLevel | None, floor: RiskLevel) -> bool:
    return level is not None and RISK_ORDER.index(level) >= RISK_ORDER.index(floor)
