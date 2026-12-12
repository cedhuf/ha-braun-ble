"""Recognise health entities of other integrations and convert their values."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, tzinfo
from typing import Any

from .model import METRICS, Measurement


@dataclass(frozen=True)
class Recognition:
    metric: str
    # A running total for the day (steps) or one value per day (sleep): one row per day, updated.
    daily: bool = False


_R = Recognition

# Keyed on the unique_id suffix, which each integration keeps stable. Listed in docs/integrations.md.
KNOWN: dict[str, dict[str, Recognition]] = {
    "withings": {
        "weight_kg": _R("weight"),
        "fat_ratio_pct": _R("body_fat"),
        "fat_mass_kg": _R("fat_mass"),
        "fat_free_mass_kg": _R("lean_body_mass"),
        "muscle_mass_kg": _R("muscle_mass"),
        "bone_mass_kg": _R("bone_mass"),
        "heart_pulse_bpm": _R("pulse"),
        "pulse_wave_velocity": _R("pulse_wave_velocity"),
        "activity_steps_today": _R("steps", daily=True),
        "activity_active_calories_burnt_today": _R("active_energy", daily=True),
        "activity_distance_today": _R("distance", daily=True),
        "sleep_total_sleep_time_seconds": _R("sleep_session", daily=True),
        "sleep_deep_duration_seconds": _R("sleep_deep", daily=True),
        "sleep_rem_duration_seconds": _R("sleep_rem", daily=True),
        "sleep_light_duration_seconds": _R("sleep_light", daily=True),
        "sleep_awake_during_sleep_seconds": _R("sleep_awake", daily=True),
        "sleep_score": _R("sleep_score", daily=True),
        "sleep_apnea_hypopnea_index": _R("apnea_hypopnea_index", daily=True),
        "sleep_respiratory_average_bpm": _R("respiratory_rate", daily=True),
    },
    "google_health": {
        "weight": _R("weight"),
        "body_fat": _R("body_fat"),
        "body_mass_index": _R("bmi"),
        "height": _R("height"),
        "steps": _R("steps", daily=True),
        "active_calories": _R("active_energy", daily=True),
        "distance": _R("distance", daily=True),
        "floors": _R("floors", daily=True),
        "resting_heart_rate": _R("resting_heart_rate", daily=True),
        "heart_rate_variability": _R("hrv_rmssd", daily=True),
        "oxygen_saturation": _R("spo2", daily=True),
        "respiratory_rate": _R("respiratory_rate", daily=True),
        "sleep_asleep": _R("sleep_session", daily=True),
        "sleep_deep": _R("sleep_deep", daily=True),
        "sleep_rem": _R("sleep_rem", daily=True),
        "sleep_light": _R("sleep_light", daily=True),
        "sleep_awake": _R("sleep_awake", daily=True),
        "vo2_max": _R("vo2_max", daily=True),
    },
}

# Integrations Local Health reads by other means.
IGNORED_PLATFORMS = {"local_health", "ha_braun_ble"}


def recognize(
    platform: str, unique_id: str, device_class: str | None, unit: str | None
) -> Recognition | None:
    if platform in IGNORED_PLATFORMS:
        return None
    if platform in KNOWN:
        return next((r for suffix, r in KNOWN[platform].items() if unique_id.endswith(f"_{suffix}")), None)
    if device_class == "weight" and unit in ("kg", "lb") and "goal" not in unique_id:
        return _R("weight")
    if unit == "bpm":
        return _R("heart_rate")
    return None


_SYNONYMS = {
    "br/min": "/min",
    "breaths/min": "/min",
    "ml/min/kg": "mL/kg/min",
    "beats/min": "bpm",
    # Withings reports kilocalories under this name.
    "calories": "kcal",
    "events/h": "/h",
}
_FACTORS = {
    ("g", "kg"): 0.001,
    ("lb", "kg"): 0.45359237,
    ("s", "min"): 1 / 60,
    ("h", "min"): 60,
    ("d", "min"): 1440,
    ("km/h", "m/s"): 1 / 3.6,
    ("m", "km"): 0.001,
    ("m", "cm"): 100,
}


def to_canonical(metric: str, value: float, unit: str | None) -> float:
    """Convert a value to the metric's canonical unit; raise ValueError when it cannot."""
    target = METRICS[metric].unit
    unit = _SYNONYMS.get(unit or "", unit or "")
    if unit == target or (unit == "" and target in ("steps", "floors", "points")):
        return value
    if (unit, target) in _FACTORS:
        return value * _FACTORS[(unit, target)]
    if (unit, target) == ("°F", "°C"):
        return (value - 32) * 5 / 9
    raise ValueError(f"cannot convert {unit!r} to {target!r} for {metric}")


def measurement(
    link: dict[str, Any], entity_id: str, state: str, unit: str | None, changed: datetime, tz: tzinfo
) -> Measurement | None:
    """The reading a linked entity's state carries, or None when it carries none."""
    try:
        value = to_canonical(link["metric"], float(state), unit)
    except ValueError:
        return None
    if link["daily"]:
        # A daily value belongs to its day, dated at midnight like Apple Health's daily summaries.
        at = datetime.combine(changed.astimezone(tz).date(), time(), tz)
        key = at.date().isoformat()
    else:
        at = changed
        key = str(int(at.timestamp() * 1000))
    return Measurement(
        id=f"{entity_id}@{key}",
        metric=link["metric"],
        value=value,
        measured_at=at,
        source=link["platform"],
        person_id=link["person_id"],
        extra={"entity_id": entity_id},
    )
