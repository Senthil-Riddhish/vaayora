"""Every number the plans and impact cards use, with its source. Change values here only.

Values are deliberately conservative where sources disagree, and the UI shows results as
"about". Each block names its source; "assumption" marks values chosen by us (no single source).
"""

from types import MappingProxyType
from typing import Final, Literal

AgeBand = Literal["0_5", "6_12", "13_17", "18_59", "60_plus"]
Activity = Literal["light", "moderate", "high"]
MaskType = Literal["none", "cloth", "surgical", "n95"]
Mode = Literal["walk", "cycle", "bus", "metro", "car", "two_wheeler", "none"]

# ---- Breathing rates ---------------------------------------------------------------------
# US EPA, Exposure Factors Handbook 2011 (EPA/600/R-09/052F), Table 6-2: recommended
# short-term inhalation rates by activity level, males and females combined (mean, m³/min),
# converted to m³/h (x 60). Age band → the nearest handbook age group (under-3s breathe a
# little less; 11-12 year olds sit in the next group):
#   0_5 → 3 to <6 y · 6_12 → 6 to <11 y · 13_17 → 11 to <16 y · 18_59 → 31 to <41 y ·
#   60_plus → 61 to <71 y.
# "light" ≈ standing, slow walking, riding in a vehicle; "moderate" ≈ brisk walking, cycling,
# play; "high" ≈ running, sport, hard exercise (the routine's "hard" effort).
BREATHING_M3H: Final = MappingProxyType(
    {
        "0_5": {"light": 0.66, "moderate": 1.26, "high": 2.22},  # 1.1E-2, 2.1E-2, 3.7E-2 m³/min
        "6_12": {"light": 0.66, "moderate": 1.32, "high": 2.52},  # 1.1E-2, 2.2E-2, 4.2E-2
        "13_17": {"light": 0.78, "moderate": 1.50, "high": 2.94},  # 1.3E-2, 2.5E-2, 4.9E-2
        "18_59": {"light": 0.72, "moderate": 1.62, "high": 2.94},  # 1.2E-2, 2.7E-2, 4.9E-2
        "60_plus": {"light": 0.72, "moderate": 1.56, "high": 2.82},  # 1.2E-2, 2.6E-2, 4.7E-2
    }
)
# A routine item's effort → the handbook's activity level (no extra multiplier on top).
EFFORT_ACTIVITY: Final[dict[str, Activity]] = {
    "light": "light",
    "moderate": "moderate",
    "hard": "high",
}

# Activity while travelling: active modes breathe harder.
COMMUTE_ACTIVITY: Final[dict[Mode, Activity]] = {
    "walk": "moderate",
    "cycle": "moderate",
    "two_wheeler": "light",
    "car": "light",
    "bus": "light",
    "metro": "light",
    "none": "light",
}
# Other time outside (walks, play, outdoor work).
OUTDOOR_ACTIVITY: Final[Activity] = "moderate"

# ---- Mask protection (share of PM2.5 kept out, as worn) -----------------------------------
# Cherrie JW et al. (2018), "Effectiveness of face masks used to protect Beijing residents
# against particulate air pollution", Occup Environ Med 75(6):446-452: filter material lets
# 0.26-29 % through, but total inward leakage while worn was 3-68 % because of poor fit; only
# one mask stayed under 10 %. We therefore credit masks for real-world fit, not the filter:
# assumption within that range, conservative.
MASK_CREDIT: Final[dict[MaskType, float]] = {
    "none": 0.0,
    "cloth": 0.1,
    "surgical": 0.3,
    "n95": 0.65,
}
# Children: masks are not advised under 6 (no credit); for 6-12, adult-sized masks fit poorly
# (van der Sande M et al. 2008, PLoS One 3(7):e2618: lower protection factors in children),
# so half credit. Assumption based on that study.
CHILD_MASK_FACTOR: Final[dict[AgeBand, float]] = {"0_5": 0.0, "6_12": 0.5}

# ---- Travel ---------------------------------------------------------------------------------
# Door-to-door speeds in Indian cities including waiting, parking and walking to stops.
# Assumption (typical peak-hour values); only used to turn travel minutes into "about" km.
SPEED_KMH: Final[dict[Mode, float]] = {
    "walk": 4.5,
    "cycle": 12.0,
    "two_wheeler": 22.0,
    "car": 20.0,
    "bus": 12.0,
    "metro": 25.0,
    "none": 0.0,
}

# CO₂ per km for the traveller (kg).
# India GHG Program, "India Specific Road Transport Emission Factors 2015", v1.0, summary
# tables (values with the paper's 10 % uplift factor):
#   car: hatchback < 1400 cc, gasoline 0.140 kg/km (per vehicle-km: a car driven alone)
#   two-wheeler: scooter < 110 cc 0.0368 kg/km
#   bus: intracity, 0.015161 kg/passenger-km
# India GHG Program, "India Specific Rail Transport Emission Factors" v1.0 (2015), step 5:
# suburban rail 0.00795 kg/pax-km, used for metro as the closest Indian electric urban-rail
# factor (no metro-specific one). It likely understates metro CO₂ on a coal-heavy grid, so
# "to_metro" savings may read a little high; the UI says the metro value is an estimate.
CO2_KG_PER_KM: Final[dict[Mode, float]] = {
    "car": 0.140,
    "two_wheeler": 0.0368,
    "bus": 0.015161,
    "metro": 0.00795,
    "walk": 0.0,
    "cycle": 0.0,
    "none": 0.0,
}
# A shared car (2 people) halves the per-person emissions.
CARPOOL_PEOPLE: Final = 2
# Working/school days in a month, to turn one day into a month. Assumption.
DAYS_PER_MONTH: Final = 22
# Short trips that are realistic on foot or by bicycle (km, whole day both ways). Assumption.
WALK_CYCLE_MAX_KM: Final = 6.0

# Everyday equivalent: a mature tree takes up about 21.8 kg CO₂ a year (48 lb; Arbor Day
# Foundation, a US estimate; Indian urban species vary widely). Shown as "about N days of
# one tree's uptake".
TREE_KG_CO2_PER_DAY: Final = 21.8 / 365

# ---- Purifier -------------------------------------------------------------------------------
# AHAM (Association of Home Appliance Manufacturers) CADR guidance: CADR (smoke) of at least
# 2/3 of the room area in ft² ≈ 5 air changes per hour for an 8 ft ceiling (AHAM states ~4.8,
# allowing for infiltration). Well-mixed room:
# concentration falls as exp(-ACH x t), so 90 % removal takes ln(10) / ACH hours
# (infiltration and indoor sources ignored, so real rooms take longer).
GOOD_ACH: Final = 4.8
OK_ACH: Final = 3.0
DEFAULT_CEILING_M: Final = 2.8  # typical Indian residential ceiling (assumption)
