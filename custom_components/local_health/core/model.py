"""Canonical metrics and the measurement record shared by every source."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class Metric:
    """A canonical metric: its unit and, for dense series, its storage resolution."""

    unit: str
    # Dense samples are stored as integers of value * scale; anything finer is refused.
    scale: int = 1


METRICS: dict[str, Metric] = {
    "body_temperature": Metric("°C", 100),
    "blood_pressure_systolic": Metric("mmHg"),
    "blood_pressure_diastolic": Metric("mmHg"),
    "pulse": Metric("bpm"),
    "heart_rate": Metric("bpm"),
    "resting_heart_rate": Metric("bpm"),
    "rr_interval": Metric("ms"),
    "hrv_rmssd": Metric("ms", 10),
    "hrv_sdnn": Metric("ms", 10),
    "spo2": Metric("%", 10),
    "respiratory_rate": Metric("/min", 10),
    "weight": Metric("kg", 1000),
    "body_fat": Metric("%", 10),
    "fat_mass": Metric("kg", 1000),
    "muscle_mass": Metric("kg", 1000),
    "bone_mass": Metric("kg", 1000),
    "pulse_wave_velocity": Metric("m/s", 100),
    "vo2_max": Metric("mL/kg/min", 10),
    "lean_body_mass": Metric("kg", 1000),
    "bmi": Metric("kg/m²", 10),
    "height": Metric("cm", 10),
    "wrist_temperature": Metric("°C", 100),
    "breathing_disturbances": Metric("/h", 10),
    "walking_heart_rate": Metric("bpm"),
    "steps": Metric("steps"),
    "active_energy": Metric("kcal"),
    "distance": Metric("km", 100),
    "floors": Metric("floors"),
    "sleep_session": Metric("min"),
    "sleep_deep": Metric("min"),
    "sleep_rem": Metric("min"),
    "sleep_light": Metric("min"),
    "sleep_awake": Metric("min"),
    "sleep_score": Metric("points"),
    "apnea_hypopnea_index": Metric("/h", 10),
}


# Day counters: amounts that add up over a day. Their samples keep the detail behind the daily
# total, finer than the daily value's resolution.
COUNTERS = {"steps": 1, "active_energy": 1000, "distance": 1000, "floors": 1}


def sample_scale(metric: str) -> int:
    """Storage resolution of a metric's dense samples."""
    return COUNTERS.get(metric, METRICS[metric].scale)


def on_scale(metric: str, value: float) -> float:
    """A value rounded to its metric's sample resolution."""
    scale = sample_scale(metric)
    return round(value * scale) / scale


@dataclass
class Measurement:
    """One discrete reading, in the canonical unit of its metric."""

    id: str
    metric: str
    value: float
    measured_at: datetime
    source: str
    person_id: str | None = None
    received_at: datetime | None = None
    device_id: str | None = None
    session_id: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.metric not in METRICS:
            raise ValueError(f"unknown metric {self.metric!r}")
        if self.measured_at.tzinfo is None:
            raise ValueError("measured_at must be timezone-aware")

    @property
    def unit(self) -> str:
        return METRICS[self.metric].unit
