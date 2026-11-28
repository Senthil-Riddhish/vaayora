"""Per-member hourly risk from the AQI category, following CPCB's health statements.

CPCB National AQI health impacts by category:
  Good: minimal impact · Satisfactory: minor breathing discomfort to sensitive people ·
  Moderate: breathing discomfort to people with lung disease such as asthma, and discomfort to
  people with heart disease, children and older adults · Poor: breathing discomfort to most
  people on prolonged exposure · Very poor: respiratory illness on prolonged exposure ·
  Severe: affects healthy people and seriously impacts those with existing diseases.

Sensitivity groups (from the statements above; no diagnosis, only the profile the family gave):
  higher  — children under 13, adults 60+, asthma, COPD, heart disease, pregnancy
  raised  — teenagers 13-17, nose/eye allergies, a reliever inhaler with nothing else recorded
  typical — everyone else
"Gets breathless easily on bad days" moves a person one group stricter (capped at higher).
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


SENSITIVITY_ORDER: tuple[Sensitivity, ...] = ("typical", "raised", "higher")


def sensitivity(
    age_band: str,
    conditions: Sequence[str],
    *,
    reliever_inhaler: bool = False,
    breathless_easily: bool = False,
) -> Sensitivity:
    """Conditions and the two yes/no answers count only when the family chose to share them
    (health consent). A reliever inhaler means at least "raised" (no diagnosis implied);
    "gets breathless easily on bad days" moves one step stricter, capped at "higher"."""
    if age_band in HIGHER_AGE_BANDS or HIGHER_CONDITIONS.intersection(conditions):
        group: Sensitivity = "higher"
    elif age_band in RAISED_AGE_BANDS or RAISED_CONDITIONS.intersection(conditions):
        group = "raised"
    else:
        group = "typical"
    if reliever_inhaler and group == "typical":
        group = "raised"
    if breathless_easily:
        index = min(SENSITIVITY_ORDER.index(group) + 1, len(SENSITIVITY_ORDER) - 1)
        group = SENSITIVITY_ORDER[index]
    return group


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
