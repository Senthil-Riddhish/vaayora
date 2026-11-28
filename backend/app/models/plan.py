"""Daily plans, impact options and the purifier calculator. Codes + numbers only: the frontend
turns codes into English or Hindi text. Every value here is computed by code."""

import datetime as dt
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.air import Category, NoWindowReason, Source, TimeWindow
from app.models.family import AgeBand, CommuteMode, Effort, RoutineKind

Day = Literal["today", "tomorrow"]
Sensitivity = Literal["typical", "raised", "higher"]
RiskLevel = Literal["low", "moderate", "high", "very_high"]
OutdoorAdvice = Literal["ok", "take_it_easy", "shorten", "avoid"]
MaskAdvice = Literal[
    "none_needed",  # low risk
    "optional",  # moderate risk: an N95 helps on long trips
    "n95_advised",
    "n95_child_fit",
    "not_for_age",  # under 6
    "unknown",  # no forecast: never turn missing data into "no mask needed"
]
OutdoorScope = Literal["best_window", "day"]
NoteCode = Literal[
    "outdoor_play_indoors",  # children: sport / PE / play indoors today
    "follow_school_advisory",  # very high risk: schools may change hours (GRAP)
    "work_from_home_if_possible",
    "commute_mask_quiet_roads",  # walk / cycle / two-wheeler
    "car_windows_recirculate",
    "mask_while_waiting",  # bus / metro: platforms and stops
    "short_trip_away_from_traffic",  # under 6: no mask, so keep trips short and quiet
]
IndoorTip = Literal[
    "windows_closed_peak",
    "air_out_in_best_window",
    "run_purifier",
    "avoid_indoor_smoke",  # incense, mosquito coils, frying, candles
]
ImpactOptionCode = Literal["to_metro", "to_bus", "carpool", "walk_or_cycle", "work_from_home"]
RoutineAction = Literal[
    "keep",  # low risk: as usual
    "take_it_easy",  # moderate risk: keep it, go a little easier
    "move",  # a cleaner time fits (see move_to)
    "shorten",  # high risk, nothing cleaner today
    "indoors",  # very high risk, or hard effort on a high-risk day: an indoor option instead
    "fixed",  # school, office, travel: can't move; mask / travel advice applies
    "past",  # already over today
    "unknown",  # no forecast for those hours
]


class HourlyRisk(BaseModel):
    time: datetime
    aqi: int | None
    category: Category | None
    risk: RiskLevel | None


class RoutineAdvice(BaseModel):
    """One routine item on the plan's day, with what to do about it."""

    kind: RoutineKind
    start: datetime
    end: datetime
    minutes: int
    effort: Effort
    risk: RiskLevel | None = Field(description="Worst risk during its usual hours")
    action: RoutineAction
    move_to: TimeWindow | None = Field(default=None, description="Only when action is move")
    move_to_risk: RiskLevel | None = None
    keep_short: bool = Field(
        default=False, description="A move into a slot that is still high risk: keep it short too"
    )
    travel_mask: MaskAdvice | None = Field(
        default=None, description="Fixed travel items: the plan's mask advice for the way"
    )


class PurifierAdvice(BaseModel):
    """Bedroom purifier, from the family's purifier and room size (purifier calculator)."""

    minutes_to_clean: int = Field(description="At least this long; longer if windows leak")
    rating: Literal["good", "ok", "undersized"]


class OutlookDay(BaseModel):
    date: dt.date
    max_risk: RiskLevel | None = Field(description="This person's highest daytime risk")
    max_category: Category | None
    best_window: TimeWindow | None = Field(description="Not given for the less certain days")
    less_certain: bool = Field(description="Days 4-5: forecast less reliable, category only")


class ExposureEstimate(BaseModel):
    """Inhaled PM2.5 on a usual day vs. following the plan (µg). An estimate, shown as "about"."""

    usual_ug: float
    planned_ug: float
    avoided_ug: float
    avoided_pct: int = Field(ge=0, le=100)


class MemberPlan(BaseModel):
    member_id: UUID
    nickname: str
    age_band: AgeBand
    # Health-derived: sensitivity (and the risk levels built on it) can reveal a condition.
    # Owner-only here; the chat (P5) may pass it to an LLM only via llm/privacy.py to Groq.
    sensitivity: Sensitivity
    date: dt.date = Field(description="Local calendar date at the home area")
    max_risk: RiskLevel | None = Field(description="Highest risk between 07:00 and 19:00")
    outdoor: OutdoorAdvice | None
    outdoor_scope: OutdoorScope | None = Field(
        description="best_window: the advice is for the cleanest window; day: no window left"
    )
    mask: MaskAdvice
    mask_upgrade: bool = Field(description="Advice is an N95 but they usually wear less")
    mask_caution: bool = Field(
        description="N95 advised for 60+, a heart/lung condition or pregnancy: wear it only "
        "if breathing stays comfortable, and ask a doctor first"
    )
    best_window: TimeWindow | None
    no_window_reason: NoWindowReason | None = None
    peak_window: TimeWindow | None = Field(description="Worst 2 h of the day (keep windows shut)")
    notes: list[NoteCode]
    indoor: list[IndoorTip]
    low_emission_tip: ImpactOptionCode | None
    exposure: ExposureEstimate | None
    routine: list[RoutineAdvice] = []
    inhaler_reminder: bool = Field(
        default=False, description="Reliever inhaler and their risk is moderate or worse"
    )
    purifier: PurifierAdvice | None = None
    outlook: list[OutlookDay] = Field(default=[], description="Only on the single-member plan")
    hourly: list[HourlyRisk] = Field(default=[], description="Only on the single-member plan")
    disclaimer: Literal[True] = True


class PlansResponse(BaseModel):
    """`GET /plans`: one plan per family member for the home area."""

    day: Day
    date: dt.date
    grid_cell: str
    timezone: str
    utc_offset_seconds: int
    source: Source
    fetched_at: datetime
    is_stale: bool
    members: list[MemberPlan]


class MemberPlanResponse(BaseModel):
    """`GET /plans/{member_id}`: one member's plan with the hourly risk."""

    day: Day
    grid_cell: str
    timezone: str
    utc_offset_seconds: int
    source: Source
    fetched_at: datetime
    is_stale: bool
    plan: MemberPlan


class ImpactOption(BaseModel):
    option: ImpactOptionCode
    co2_kg_day: float
    co2_kg_month: float
    tree_days_month: int = Field(description="Days of one tree's CO₂ uptake (monthly saving)")


class MemberImpact(BaseModel):
    member_id: UUID
    nickname: str
    commute_mode: CommuteMode
    distance_km: float = Field(description="About, from daily travel minutes x typical speed")
    options: list[ImpactOption]
    done_today: list[ImpactOptionCode] = []


class ImpactOptions(BaseModel):
    members: list[MemberImpact]
    days_per_month: int


class ActionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    member_id: UUID
    option: ImpactOptionCode
    local_date: dt.date = Field(description="The user's local date (within a day of UTC today)")


class ActionLog(BaseModel):
    id: UUID
    member_id: UUID
    option: ImpactOptionCode
    local_date: dt.date
    co2_kg: float


class ImpactSummary(BaseModel):
    month: str = Field(pattern=r"^\d{4}-\d{2}$")
    co2_kg: float
    actions: int
    tree_days: int


class PurifierResult(BaseModel):
    room_m2: float
    height_m: float
    cadr_m3h: float
    volume_m3: float
    air_changes_per_hour: float
    minutes_to_clean: int = Field(description="Minutes to remove ~90 % of particles")
    rating: Literal["good", "ok", "undersized"]
