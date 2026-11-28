"""AI-written explanations for one member's plan page (`GET /plans/{member_id}/story`).

The plan itself (every action, time, number and risk level) comes from code. A story only
explains it in personal words. Each field is optional: a missing or rejected field means the
page shows its rule-based text instead.
"""

import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field

from app.models.chat import Language
from app.models.plan import Day

StorySource = Literal["ai", "off", "unavailable"]
WhyKey = Literal["going_out", "mask", "home", "travel"]


class PlanStory(BaseModel):
    brief: str | None = Field(default=None, description="At most 2 sentences about the day")
    routine: list[str | None] = Field(
        default=[], description="One line per routine item, in the plan's order (None: use code)"
    )
    why: dict[WhyKey, str] = Field(default={}, description="One sentence per action card")
    next_days: str | None = None


class StoryResponse(BaseModel):
    day: Day
    date: dt.date | None
    language: Language
    source: StorySource = Field(
        description="ai: written by AI from Vaayora's data · off: turned off in Settings · "
        "unavailable: the AI was busy or its answer failed a check (use the plan's own text)"
    )
    story: PlanStory = PlanStory()
    # Health-related text: the page always shows the fixed "not medical advice" line with it.
    disclaimer: Literal[True] = True
