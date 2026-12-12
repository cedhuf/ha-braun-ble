"""Recognise health entities of other integrations and convert their values."""

from __future__ import annotations

from dataclasses import dataclass

from .model import METRICS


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
        "muscle_mass_kg": _R("muscle_mass"),
        "bone_mass_kg": _R("bone_mass"),
        "heart_pulse_bpm": _R("pulse"),
        "pulse_wave_velocity": _R("pulse_wave_velocity"),
        "activity_steps_today": _R("steps", daily=True),
        "sleep_total_sleep_time_seconds": _R("sleep_session", daily=True),
        "sleep_respiratory_average_bpm": _R("respiratory_rate", daily=True),
    },
    "google_health": {
        "weight": _R("weight"),
        "body_fat": _R("body_fat"),
        "steps": _R("steps", daily=True),
        "resting_heart_rate": _R("resting_heart_rate", daily=True),
        "heart_rate_variability": _R("hrv_rmssd", daily=True),
        "oxygen_saturation": _R("spo2", daily=True),
        "respiratory_rate": _R("respiratory_rate", daily=True),
        "sleep_asleep": _R("sleep_session", daily=True),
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


_SYNONYMS = {"br/min": "/min", "breaths/min": "/min", "ml/min/kg": "mL/kg/min", "beats/min": "bpm"}
_FACTORS = {
    ("g", "kg"): 0.001,
    ("lb", "kg"): 0.45359237,
    ("s", "min"): 1 / 60,
    ("h", "min"): 60,
    ("d", "min"): 1440,
    ("km/h", "m/s"): 1 / 3.6,
}


def to_canonical(metric: str, value: float, unit: str | None) -> float:
    """Convert a value to the metric's canonical unit; raise ValueError when it cannot."""
    target = METRICS[metric].unit
    unit = _SYNONYMS.get(unit or "", unit or "")
    if unit == target or (unit == "" and target == "steps"):
        return value
    if (unit, target) in _FACTORS:
        return value * _FACTORS[(unit, target)]
    if (unit, target) == ("°F", "°C"):
        return (value - 32) * 5 / 9
    raise ValueError(f"cannot convert {unit!r} to {target!r} for {metric}")
