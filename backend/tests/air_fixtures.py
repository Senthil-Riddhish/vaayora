"""Synthetic API bodies shaped exactly like the real Open-Meteo / OpenAQ responses
(shapes verified against the live APIs on 2026-11-27). Values are chosen so results are
easy to check by hand."""

from datetime import UTC, datetime, timedelta
from typing import Any

IST = 19800

# Delhi winter values (µg/m³): PM2.5 186 -> sub-index 351 (Very Poor)
WINTER = {
    "pm2_5": 186.0,
    "pm10": 290.0,
    "nitrogen_dioxide": 61.0,
    "sulphur_dioxide": 12.0,
    "carbon_monoxide": 1900.0,
    "ozone": 18.0,
}


def local_midnight_yesterday(now: datetime, offset: int = IST) -> datetime:
    """Naive local datetime for yesterday 00:00 at the location (Open-Meteo past_days=1)."""
    local_now = (now + timedelta(seconds=offset)).replace(tzinfo=None)
    return local_now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=1)


def air_body(
    now: datetime | None = None, values: dict[str, float] | None = None, hours: int = 120
) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    start = local_midnight_yesterday(now)
    times = [(start + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(hours)]
    vals = values or WINTER
    hourly: dict[str, Any] = {"time": times}
    for name, value in vals.items():
        hourly[name] = [value] * hours
    return {
        "latitude": 28.7,
        "longitude": 77.3,
        "utc_offset_seconds": IST,
        "timezone": "Asia/Kolkata",
        "hourly_units": {"time": "iso8601"},
        "hourly": hourly,
    }


def weather_body(now: datetime | None = None, hours: int = 120) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    start = local_midnight_yesterday(now)
    return {
        "utc_offset_seconds": IST,
        "timezone": "Asia/Kolkata",
        "hourly": {
            "time": [(start + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(hours)],
            "temperature_2m": [12.5] * hours,
            "wind_speed_10m": [3.0] * hours,
            "boundary_layer_height": [150.0] * (hours - 1) + [None],
        },
    }


def iso(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def openaq_locations(now: datetime) -> dict[str, Any]:
    def sensor(sid: int, name: str, units: str) -> dict[str, Any]:
        return {"id": sid, "parameter": {"id": 0, "name": name, "units": units}}

    return {
        "meta": {"found": 3},
        "results": [
            {  # nearest but dead since 2018 -> must be skipped
                "id": 103,
                "name": "Income Tax Office",
                "distance": 2900.0,
                "datetimeLast": {"utc": "2018-02-22T03:45:00Z"},
                "provider": {"name": "CPCB"},
                "sensors": [sensor(1, "pm25", "µg/m³")],
            },
            {  # active, has duplicates and a ppb sensor
                "id": 235,
                "name": "Anand Vihar, New Delhi - DPCC",
                "distance": 6465.3,
                "datetimeLast": {"utc": iso(now - timedelta(minutes=40))},
                "provider": {"name": "CPCB"},
                "sensors": [
                    sensor(384, "pm25", "µg/m³"),  # stale duplicate
                    sensor(9610, "pm25", "µg/m³"),
                    sensor(9609, "pm10", "µg/m³"),
                    sensor(9608, "o3", "µg/m³"),
                    sensor(9607, "no2", "ppb"),  # unreliable unit -> skipped
                    sensor(9605, "co", "mg/m³"),
                    sensor(9613, "temperature", "c"),
                ],
            },
            {  # active but farther
                "id": 236,
                "name": "Mandir Marg",
                "distance": 9100.0,
                "datetimeLast": {"utc": iso(now - timedelta(minutes=20))},
                "provider": {"name": "CPCB"},
                "sensors": [sensor(700, "pm10", "µg/m³")],
            },
        ],
    }


def openaq_latest(now: datetime) -> dict[str, Any]:
    recent = {"utc": iso(now - timedelta(minutes=40))}
    old = {"utc": "2018-01-23T04:30:00Z"}
    return {
        "results": [
            {"sensorsId": 384, "datetime": old, "value": 17.0},
            {"sensorsId": 9610, "datetime": recent, "value": 90.0},
            {"sensorsId": 9609, "datetime": recent, "value": 298.0},
            {"sensorsId": 9608, "datetime": recent, "value": 1.1},
            {"sensorsId": 9607, "datetime": recent, "value": 45.0},
            {"sensorsId": 9605, "datetime": recent, "value": 1.2},
        ]
    }


def openaq_hours(last_end: datetime, value: float, count: int = 24) -> dict[str, Any]:
    results = []
    for i in range(count):
        end = last_end - timedelta(hours=count - 1 - i)
        results.append(
            {
                "value": value,
                "period": {
                    "datetimeFrom": {"utc": iso(end - timedelta(hours=1))},
                    "datetimeTo": {"utc": iso(end)},
                },
            }
        )
    return {"results": results}
