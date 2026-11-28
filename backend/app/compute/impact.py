"""Low-emission travel options and the CO₂ each one saves (factors and sources: factors.py).

Distance is an estimate: daily travel minutes (both ways) x typical door-to-door speed.
Savings = (current mode - new mode) CO₂ per km x distance. Options that save nothing are left
out; the biggest saving comes first.
"""

import math

from app.compute.factors import (
    CARPOOL_PEOPLE,
    CO2_KG_PER_KM,
    DAYS_PER_MONTH,
    SPEED_KMH,
    TREE_KG_CO2_PER_DAY,
    WALK_CYCLE_MAX_KM,
    Mode,
)
from app.models.plan import ImpactOption, ImpactOptionCode


def distance_km(mode: Mode, minutes: int) -> float:
    if minutes < 0:
        raise ValueError("minutes must be >= 0")
    return round(minutes / 60 * SPEED_KMH[mode], 1)


def tree_days(co2_kg: float) -> int:
    return math.floor(co2_kg / TREE_KG_CO2_PER_DAY + 0.5)


def _new_factor(mode: Mode, option: ImpactOptionCode) -> float:
    if option == "to_metro":
        return CO2_KG_PER_KM["metro"]
    if option == "to_bus":
        return CO2_KG_PER_KM["bus"]
    if option == "carpool":
        return CO2_KG_PER_KM[mode] / CARPOOL_PEOPLE
    return 0.0  # walk_or_cycle, work_from_home


def candidate_options(mode: Mode, km: float) -> list[ImpactOptionCode]:
    if km <= 0 or CO2_KG_PER_KM[mode] == 0:
        return []
    options: list[ImpactOptionCode] = []
    if mode in ("car", "two_wheeler"):
        options += ["to_metro", "to_bus"]
    if mode == "car":
        options.append("carpool")
    if mode == "bus":
        options.append("to_metro")
    if km <= WALK_CYCLE_MAX_KM:
        options.append("walk_or_cycle")
    options.append("work_from_home")
    return options


def saving_kg(mode: Mode, option: ImpactOptionCode, km: float) -> float:
    return max(CO2_KG_PER_KM[mode] - _new_factor(mode, option), 0.0) * km


def options_for(mode: Mode, minutes: int) -> list[ImpactOption]:
    km = distance_km(mode, minutes)
    result: list[ImpactOption] = []
    for option in candidate_options(mode, km):
        day = saving_kg(mode, option, km)
        if day <= 0:
            continue
        month = day * DAYS_PER_MONTH
        result.append(
            ImpactOption(
                option=option,
                co2_kg_day=round(day, 2),
                co2_kg_month=round(month, 1),
                tree_days_month=tree_days(month),
            )
        )
    return sorted(result, key=lambda o: o.co2_kg_day, reverse=True)


def best_option(mode: Mode, minutes: int) -> ImpactOptionCode | None:
    """The biggest everyday change (working from home is not a travel tip)."""
    travel = [o for o in options_for(mode, minutes) if o.option != "work_from_home"]
    return travel[0].option if travel else None
