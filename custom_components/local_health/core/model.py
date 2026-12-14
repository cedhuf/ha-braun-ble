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
    # One value per day: two origins on the same day are two counts that compete, not a copy.
    daily: bool = False
    # A day counter, an amount that adds up over a day: its samples keep the detail behind the
    # daily total, at this resolution, finer than the daily value's.
    counted: int = 0


METRICS: dict[str, Metric] = {
    "body_temperature": Metric("°C", 100),
    "blood_pressure_systolic": Metric("mmHg"),
    "blood_pressure_diastolic": Metric("mmHg"),
    "pulse": Metric("bpm"),
    "heart_rate": Metric("bpm"),
    "resting_heart_rate": Metric("bpm", daily=True),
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
    "walking_heart_rate": Metric("bpm", daily=True),
    "steps": Metric("steps", daily=True, counted=1),
    "active_energy": Metric("kcal", daily=True, counted=1000),
    "distance": Metric("km", 100, daily=True, counted=1000),
    "floors": Metric("floors", daily=True, counted=1),
    "sleep_session": Metric("min", daily=True),
    "sleep_deep": Metric("min", daily=True),
    "sleep_rem": Metric("min", daily=True),
    "sleep_light": Metric("min", daily=True),
    "sleep_awake": Metric("min", daily=True),
    "sleep_score": Metric("points", daily=True),
    "readiness": Metric("points", daily=True),
    # Google's cardio load: the day's effort on the heart, summed over its minutes.
    "cardio_load": Metric("load", 10, daily=True),
    "apnea_hypopnea_index": Metric("/h", 10, daily=True),
    "skin_temperature": Metric("°C", 100),
    "body_water": Metric("kg", 1000),
    "extracellular_water": Metric("kg", 1000),
    "intracellular_water": Metric("kg", 1000),
    "visceral_fat": Metric("index", 10),
    "vascular_age": Metric("years"),
    "metabolic_age": Metric("years"),
    "basal_metabolic_rate": Metric("kcal/day"),
    "electrodermal_activity": Metric("%", 10),
    "electrodermal_activity_left": Metric("%", 10),
    "electrodermal_activity_right": Metric("%", 10),
    "sleep_in_bed": Metric("min", daily=True),
    "sleep_latency": Metric("min", daily=True),
    "sleep_after_wake": Metric("min", daily=True),
    "sleep_efficiency": Metric("%", 10),
    "sleep_wake_count": Metric("count"),
    "sleep_out_of_bed_count": Metric("count"),
    "sleep_rem_count": Metric("count"),
    "sleep_heart_rate": Metric("bpm"),
    "sleep_heart_rate_min": Metric("bpm"),
    "sleep_heart_rate_max": Metric("bpm"),
    "sleep_hrv_start": Metric("ms", 10),
    "sleep_hrv_end": Metric("ms", 10),
    "respiratory_rate_min": Metric("/min", 10),
    "respiratory_rate_max": Metric("/min", 10),
    "breathing_intensity": Metric("index", 10),
    "snoring": Metric("min"),
    "snoring_episodes": Metric("count"),
    "total_energy": Metric("kcal", daily=True),
    "elevation": Metric("m", 10, daily=True),
    "activity_light": Metric("min", daily=True),
    "activity_moderate": Metric("min", daily=True),
    "activity_vigorous": Metric("min", daily=True),
    "activity_active": Metric("min", daily=True),
    "sedentary": Metric("min", daily=True),
    # Fitbit's active zone minutes: a minute in the cardio or peak zone counts twice.
    "zone_minutes": Metric("AZM", daily=True),
    "zone_fat_burn": Metric("AZM", daily=True),
    "zone_cardio": Metric("AZM", daily=True),
    "zone_peak": Metric("AZM", daily=True),
    "water_intake": Metric("L", 1000),
    "energy_intake": Metric("kcal"),
    "fat_energy": Metric("kcal"),
    "fat": Metric("g", 10),
    "carbohydrates": Metric("g", 10),
    "protein": Metric("g", 10),
    "fiber": Metric("g", 10),
    "sugar": Metric("g", 10),
    "sodium": Metric("g", 1000),
}


DAILY = {name for name, metric in METRICS.items() if metric.daily}
COUNTERS = {name: metric.counted for name, metric in METRICS.items() if metric.counted}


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
