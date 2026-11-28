"""Daily plans and impact for the signed-in family: profile (DB) + forecast (cached API) ->
compute. No LLM anywhere; every number comes from app/compute."""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from app.compute import daily_plan, impact
from app.compute.factors import DAYS_PER_MONTH
from app.compute.grid import from_id
from app.db.actions import ActionRepo
from app.errors import AppError
from app.models.air import DayOutlook, Forecast
from app.models.family import HomePurifier, Member
from app.models.plan import (
    ActionIn,
    ActionLog,
    Day,
    ImpactOptionCode,
    ImpactOptions,
    ImpactSummary,
    MemberImpact,
    MemberPlan,
    MemberPlanResponse,
    PlansResponse,
)
from app.services.air import AirService, DataUnavailable
from app.services.family import FamilyService

# Today plus 5 more days, for the member plan's outlook.
OUTLOOK_HOURS = 24 * 6
OUTLOOK_DAYS = 5


class HomeRequired(AppError):
    status_code = 409
    code = "home_required"


class OptionNotAvailable(AppError):
    status_code = 422
    code = "option_not_available"


class InvalidDate(AppError):
    status_code = 422
    code = "invalid_date"


def check_local_date(local_date: date, now: datetime | None = None) -> None:
    """The browser's date must be within a day of today in UTC (covers every time zone)."""
    today = (now or datetime.now(UTC)).date()
    if abs((local_date - today).days) > 1:
        raise InvalidDate("That date is not today.")


def month_bounds(month: str) -> tuple[date, date]:
    try:
        first = datetime.strptime(month + "-01", "%Y-%m-%d").date()
    except ValueError as exc:
        raise InvalidDate("Month must look like 2026-11.") from exc
    if not 2020 <= first.year <= 2100:
        raise InvalidDate("Month must look like 2026-11.")
    next_month = (first.replace(day=28) + timedelta(days=4)).replace(day=1)
    return first, next_month - timedelta(days=1)


@dataclass
class PlanService:
    family: FamilyService
    air: AirService
    actions: ActionRepo

    async def _home_forecast(self, user_id: UUID) -> tuple[Forecast, HomePurifier | None]:
        me = await self.family.me(user_id)
        if me.home is None:
            raise HomeRequired("Set your home area in Settings to get daily plans.")
        try:
            cell = from_id(me.home.grid_cell)
        except ValueError:  # damaged stored value: ask for the home area again
            raise HomeRequired("Set your home area in Settings to get daily plans.") from None
        forecast = await self.air.forecast(cell, hours=OUTLOOK_HOURS, days=OUTLOOK_DAYS)
        return forecast, me.purifier

    @staticmethod
    def _outlook(forecast: Forecast, day: Day) -> DayOutlook:
        index = 0 if day == "today" else 1
        if index >= len(forecast.days):
            raise DataUnavailable("The forecast for that day is not available yet.")
        return forecast.days[index]

    @classmethod
    def plan_for(
        cls,
        member: Member,
        forecast: Forecast,
        day: Day,
        *,
        include_hourly: bool,
        purifier: HomePurifier | None = None,
    ) -> MemberPlan:
        outlook = cls._outlook(forecast, day)
        start = 0 if day == "today" else 1
        outlook_days = (
            daily_plan.outlook(
                daily_plan.member_group(member),
                forecast.hours,
                forecast.days[start:],  # the plan's own day first, then the days after it
                forecast.utc_offset_seconds,
            )
            if include_hourly
            else None
        )
        return daily_plan.member_plan(
            member,
            day=outlook.date,
            day_hours=daily_plan.hours_on(
                forecast.hours, outlook.date, forecast.utc_offset_seconds
            ),
            best_window=outlook.best_window,
            no_window_reason=outlook.no_window_reason,
            utc_offset_seconds=forecast.utc_offset_seconds,
            include_hourly=include_hourly,
            purifier=purifier,
            outlook_days=outlook_days,
            not_before=datetime.now(UTC) if day == "today" else None,
        )

    async def plans(self, user_id: UUID, day: Day) -> PlansResponse:
        forecast, purifier = await self._home_forecast(user_id)
        members = await self.family.list_members(user_id)
        plans = [
            self.plan_for(m, forecast, day, include_hourly=False, purifier=purifier)
            for m in members
        ]
        return PlansResponse(
            day=day,
            date=self._outlook(forecast, day).date,
            grid_cell=forecast.grid_cell,
            timezone=forecast.timezone,
            utc_offset_seconds=forecast.utc_offset_seconds,
            source=forecast.source,
            fetched_at=forecast.fetched_at,
            is_stale=forecast.is_stale,
            members=plans,
        )

    async def member_plan(self, user_id: UUID, member_id: UUID, day: Day) -> MemberPlanResponse:
        member = await self.family.get_member(user_id, member_id)  # 404 if not theirs
        forecast, purifier = await self._home_forecast(user_id)
        return MemberPlanResponse(
            day=day,
            grid_cell=forecast.grid_cell,
            timezone=forecast.timezone,
            utc_offset_seconds=forecast.utc_offset_seconds,
            source=forecast.source,
            fetched_at=forecast.fetched_at,
            is_stale=forecast.is_stale,
            plan=self.plan_for(member, forecast, day, include_hourly=True, purifier=purifier),
        )

    # ---- impact ------------------------------------------------------------------------

    async def impact_options(self, user_id: UUID, local_date: date) -> ImpactOptions:
        check_local_date(local_date)
        members = await self.family.list_members(user_id)
        done: dict[UUID, list[ImpactOptionCode]] = {}
        for row in await self.actions.done_on(user_id, local_date):
            done.setdefault(row["member_id"], []).append(row["option"])
        return ImpactOptions(
            days_per_month=DAYS_PER_MONTH,
            members=[
                MemberImpact(
                    member_id=m.id,
                    nickname=m.nickname,
                    commute_mode=m.commute_mode,
                    distance_km=impact.distance_km(m.commute_mode, m.commute_minutes),
                    options=impact.options_for(m.commute_mode, m.commute_minutes),
                    done_today=sorted(done.get(m.id, [])),
                )
                for m in members
            ],
        )

    async def record_action(self, user_id: UUID, body: ActionIn) -> ActionLog:
        check_local_date(body.local_date)
        member = await self.family.get_member(user_id, body.member_id)  # 404 if not theirs
        # The saving is recomputed here from the stored profile; the browser sends no numbers.
        options = {
            o.option: o for o in impact.options_for(member.commute_mode, member.commute_minutes)
        }
        chosen = options.get(body.option)
        if chosen is None:
            raise OptionNotAvailable("That option does not apply to this family member.")
        row = await self.actions.add_action(
            user_id, uuid.uuid4(), member.id, body.option, body.local_date, chosen.co2_kg_day
        )
        return ActionLog(
            id=row["id"],
            member_id=row["member_id"],
            option=row["option"],
            local_date=row["local_date"],
            co2_kg=float(row["co2_kg"]),
        )

    async def summary(self, user_id: UUID, month: str) -> ImpactSummary:
        first, last = month_bounds(month)
        co2_kg, count = await self.actions.totals(user_id, first, last)
        return ImpactSummary(
            month=month,
            co2_kg=round(co2_kg, 2),
            actions=count,
            tree_days=impact.tree_days(co2_kg),
        )
