"""`POST /chat` request/response and the router's JSON plan."""

import datetime as dt
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.models.air import Category, Source
from app.models.plan import RiskLevel

Language = Literal["en", "hi"]
Intent = Literal[
    "aqi_now",  # how is the air now
    "forecast",  # later today / tomorrow
    "activity_timing",  # when can (someone) go out / walk / play
    "mask_advice",
    "school_office",  # school, outdoor sport, commute, work from home
    "indoor_tips",  # windows, purifier, indoor air
    "impact_choice",  # greener travel, emissions saved
    "health_concern",  # symptoms, conditions, "is it safe for my asthma"
    "member_info",  # about a family member themselves: "do you know Sanju?"
    "explain_why",  # why is it so bad today
    "purifier",
    "greeting",
    "general",  # other air-pollution questions
    "out_of_scope",  # not about air at all
]
When = Literal["now", "morning", "afternoon", "evening", "night", "today", "tomorrow"]
Mode = Literal["fast", "ai", "template"]

Message = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class IntentPlan(BaseModel):
    """What the router (or the keyword matcher) decided. Validated; anything else is rejected."""

    model_config = ConfigDict(extra="ignore")

    intent: Intent
    member: str | None = Field(default=None, max_length=20, description='e.g. "member A"')
    when: When | None = None


class ChatTurn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "assistant"]
    text: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]


class ChatIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: Message
    history: list[ChatTurn] = Field(default=[], max_length=4)
    language: Language = "en"
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    local_date: dt.date | None = Field(
        default=None, description="The user's local date; signed-in chats are saved for it"
    )

    @model_validator(mode="after")
    def _both_or_neither(self) -> "ChatIn":
        if (self.lat is None) != (self.lon is None):
            raise ValueError("lat and lon go together")
        return self


class ChartPoint(BaseModel):
    time: datetime
    aqi: int | None
    category: Category | None
    risk: RiskLevel | None = None


class ChatChart(BaseModel):
    """Built by code from the forecast or the member's plan; never by the AI."""

    kind: Literal["aqi", "risk"]
    timezone: str
    points: list[ChartPoint]
    title: str


class ChatSource(BaseModel):
    source: Source
    observed_at: datetime
    is_stale: bool
    station_name: str | None = None


class ChatOut(BaseModel):
    reply: str
    intent: Intent
    mode: Mode = Field(description="fast: no AI · ai: worded by an AI from code facts · template")
    language: Language
    facts: dict[str, Any] = Field(description="The verified facts the reply is based on")
    chart: ChatChart | None = None
    sources: list[ChatSource] = []
    disclaimer: str | None = None
    sign_in_required: bool = False
    saved: bool = Field(default=False, description="Saved to today's chat history")


class ChatHistoryMessage(BaseModel):
    id: UUID
    role: Literal["user", "assistant"]
    language: Language
    text: str
    answer: ChatOut | None = None
    created_at: datetime


class ChatHistoryOut(BaseModel):
    """Today's saved chat (deleted automatically once the date changes)."""

    local_date: dt.date
    messages: list[ChatHistoryMessage]
