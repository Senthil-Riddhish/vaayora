"""Profile, consent and family-member models (API requests and responses).

Values are codes; the frontend turns them into English or Hindi.
"""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

# Bump when the consent text shown to users changes; users then see it again.
# Bump when the privacy notice changes (2026-11-28: today's chat is saved for the day;
# 2026-11-28.2: anonymised plan details go to Groq for AI-written explanations).
CONSENT_VERSION = "2026-11-28.2"
MAX_MEMBERS = 10

Language = Literal["en", "hi"]
AgeBand = Literal["0_5", "6_12", "13_17", "18_59", "60_plus"]
CommuteMode = Literal["walk", "cycle", "bus", "metro", "car", "two_wheeler", "none"]
MaskType = Literal["none", "cloth", "surgical", "n95"]
Condition = Literal["asthma", "copd", "heart", "pregnant", "allergies"]

RoutineKind = Literal["walk", "school", "office", "travel_out", "travel_back", "play", "exercise"]
Effort = Literal["light", "moderate", "hard"]

CHILD_BANDS: frozenset[str] = frozenset({"0_5", "6_12"})
MAX_ROUTINE_ITEMS = 6

Nickname = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]
PlaceLabel = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
OutdoorMinutes = Annotated[int, Field(ge=0, le=1440)]
CommuteMinutes = Annotated[int, Field(ge=0, le=600)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RoutineItem(Strict):
    """One part of a person's usual day. Times are local, whole hours only (privacy: rounded)."""

    kind: RoutineKind
    start_hour: int = Field(ge=0, le=23, description="Local hour it usually starts")
    minutes: int = Field(ge=10, le=600, description="How long it usually takes")
    effort: Effort = Field(default="moderate", description="How hard they usually breathe")


Routine = Annotated[list[RoutineItem], Field(max_length=MAX_ROUTINE_ITEMS)]


class HomePurifier(BaseModel):
    """The family's air purifier (optional), for the bedroom advice."""

    cadr_m3h: float = Field(ge=10, le=3000, description="Clean air delivery rate, m³/h")
    room_m2: float = Field(ge=3, le=200, description="Floor area of the room it is in, m²")


class HomeLocation(BaseModel):
    label: str | None = Field(description="Place name; null when chosen by GPS ('near you')")
    grid_cell: str
    lat: float = Field(description="Grid-cell centre (about 11 km area), not an exact point")
    lon: float


class Consent(BaseModel):
    version: str
    current_version: str
    given_at: datetime
    health: bool
    is_current: bool


class Me(BaseModel):
    user_id: UUID
    language: Language
    home: HomeLocation | None
    consent: Consent | None
    member_count: int
    purifier: HomePurifier | None = None
    ai_explanations: bool = Field(
        default=True, description="Show AI-written explanations on plan pages (Groq only)"
    )
    onboarding_complete: bool = Field(
        description="Consent at the current version, a home area and at least one member"
    )
    consent_version: str = Field(description="Version the consent screen must show")


class ConsentIn(Strict):
    health: bool = Field(description="Also store health conditions (optional, encrypted)")


class SettingsIn(Strict):
    """Home area: send `lat` + `lon` (optionally with `home_label`) to replace it."""

    language: Language | None = None
    home_label: PlaceLabel | None = None
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    purifier: HomePurifier | None = Field(default=None, description="Set or replace it")
    remove_purifier: bool = False
    ai_explanations: bool | None = None


class MemberBase(Strict):
    nickname: Nickname
    age_band: AgeBand
    commute_mode: CommuteMode = "none"
    commute_minutes: CommuteMinutes = Field(default=0, description="Daily travel time")
    outdoor_minutes: OutdoorMinutes = Field(
        default=0, description="Other time outside (walks, play, outdoor work)"
    )
    mask_type: MaskType = "none"
    conditions: list[Condition] = Field(default_factory=list, max_length=5)
    routine: Routine = Field(default_factory=list)
    sleeps_in_purifier_room: bool = False
    # Health details (need health consent; encrypted with the conditions).
    reliever_inhaler: bool = False
    breathless_easily: bool = Field(default=False, description="Gets breathless on bad days")

    @field_validator("conditions")
    @classmethod
    def _unique(cls, value: list[Condition]) -> list[Condition]:
        return sorted(set(value))


class MemberIn(MemberBase):
    pass


class MemberPatch(Strict):
    nickname: Nickname | None = None
    age_band: AgeBand | None = None
    commute_mode: CommuteMode | None = None
    commute_minutes: CommuteMinutes | None = None
    outdoor_minutes: OutdoorMinutes | None = None
    mask_type: MaskType | None = None
    conditions: list[Condition] | None = Field(default=None, max_length=5)
    routine: Routine | None = None
    sleeps_in_purifier_room: bool | None = None
    reliever_inhaler: bool | None = None
    breathless_easily: bool | None = None

    @field_validator("conditions")
    @classmethod
    def _unique(cls, value: list[Condition] | None) -> list[Condition] | None:
        return None if value is None else sorted(set(value))


class Member(BaseModel):
    id: UUID
    nickname: str
    age_band: AgeBand
    commute_mode: CommuteMode
    commute_minutes: int
    outdoor_minutes: int
    mask_type: MaskType
    conditions: list[Condition]
    routine: list[RoutineItem] = []
    sleeps_in_purifier_room: bool = False
    reliever_inhaler: bool = False
    breathless_easily: bool = False
    created_at: datetime
