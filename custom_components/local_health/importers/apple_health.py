"""Read an Apple Health export (the zip from the Health app) into Local Health measurements.

The export is one XML file that can exceed 2 GB once unzipped: it is parsed as a stream and
never loaded whole. Heart rate goes to a dense series; daily steps and nightly sleep are
totalled per source, keeping the source with the largest total (iPhone and Watch both count
the same steps).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import hashlib
from typing import IO
import xml.etree.ElementTree as ET
import zipfile

from ..core.model import METRICS, Measurement
from ..core.store import to_ms

SOURCE = "apple_health"
_HK = "HKQuantityTypeIdentifier"

# Apple type: (metric, factor from Apple's unit to the metric's unit)
DISCRETE: dict[str, tuple[str, float]] = {
    "RestingHeartRate": ("resting_heart_rate", 1),
    "HeartRateVariabilitySDNN": ("hrv_sdnn", 1),
    "OxygenSaturation": ("spo2", 100),
    "RespiratoryRate": ("respiratory_rate", 1),
    "BodyMass": ("weight", 1),
    "BodyFatPercentage": ("body_fat", 100),
    "VO2Max": ("vo2_max", 1),
    "BloodPressureSystolic": ("blood_pressure_systolic", 1),
    "BloodPressureDiastolic": ("blood_pressure_diastolic", 1),
    "BodyTemperature": ("body_temperature", 1),
}
STAGES = {
    "HKCategoryValueSleepAnalysisAwake": "awake",
    "HKCategoryValueSleepAnalysisAsleepREM": "rem",
    "HKCategoryValueSleepAnalysisAsleepCore": "core",
    "HKCategoryValueSleepAnalysisAsleepDeep": "deep",
    "HKCategoryValueSleepAnalysisAsleep": "asleep",
    "HKCategoryValueSleepAnalysisAsleepUnspecified": "asleep",
}
ASLEEP = {
    "HKCategoryValueSleepAnalysisAsleep",
    "HKCategoryValueSleepAnalysisAsleepUnspecified",
    "HKCategoryValueSleepAnalysisAsleepCore",
    "HKCategoryValueSleepAnalysisAsleepDeep",
    "HKCategoryValueSleepAnalysisAsleepREM",
}


def apple_time(text: str) -> datetime:
    """'2025-09-29 06:35:18 +0100' to an aware datetime."""
    return datetime.strptime(text, "%Y-%m-%d %H:%M:%S %z")


def convert(kind: str, unit: str | None, value: float) -> float:
    if kind == "BodyMass" and unit == "lb":
        return value * 0.45359237
    if kind == "BodyTemperature" and unit == "degF":
        return (value - 32) / 1.8
    return value * DISCRETE[kind][1]


@dataclass
class Result:
    measurements: list[Measurement] = field(default_factory=list)
    heart_rate: list[tuple[datetime, float]] = field(default_factory=list)
    # (local day, source): total
    steps: dict[tuple[str, str], float] = field(default_factory=dict)
    sleep: dict[tuple[str, str], float] = field(default_factory=dict)
    days: dict[str, datetime] = field(default_factory=dict)
    # (night, source): [(start ms, end ms, stage)]
    stages: dict[tuple[str, str], list[tuple[int, int, str]]] = field(default_factory=dict)


class _Counting:
    """A file wrapper that counts what was read, for progress."""

    def __init__(self, raw: IO[bytes]) -> None:
        self.raw = raw
        self.done = 0

    def read(self, size: int = -1) -> bytes:
        data = self.raw.read(size)
        self.done += len(data)
        return data


def _id(person_id: str, *parts: str) -> str:
    return f"{SOURCE}_{person_id[:8]}_" + hashlib.sha1("|".join(parts).encode()).hexdigest()[:16]


def _record(person_id: str, attrs: dict[str, str], result: Result) -> None:
    kind = attrs.get("type", "")
    source = attrs.get("sourceName", "")
    if kind.startswith(_HK):
        kind = kind[len(_HK) :]
        try:
            value = float(attrs["value"])
        except (KeyError, ValueError):
            return
        if kind == "HeartRate":
            # Some sources average beats into fractions; the series keeps the metric's resolution.
            scale = METRICS["heart_rate"].scale
            result.heart_rate.append((apple_time(attrs["startDate"]), round(value * scale) / scale))
        elif kind == "StepCount":
            start = apple_time(attrs["startDate"])
            day = start.date().isoformat()
            result.days.setdefault(day, start.replace(hour=0, minute=0, second=0))
            result.steps[day, source] = result.steps.get((day, source), 0) + value
        elif kind in DISCRETE:
            metric = DISCRETE[kind][0]
            result.measurements.append(
                Measurement(
                    id=_id(person_id, kind, attrs["startDate"], attrs["value"], source),
                    metric=metric,
                    value=convert(kind, attrs.get("unit"), value),
                    measured_at=apple_time(attrs["startDate"]),
                    source=SOURCE,
                    person_id=person_id,
                    extra={"app": source} if source else {},
                )
            )
    elif kind == "HKCategoryTypeIdentifierSleepAnalysis" and attrs.get("value") in STAGES:
        start, end = apple_time(attrs["startDate"]), apple_time(attrs["endDate"])
        # Sleep runs noon to noon: a night belongs to the day one wakes up, both halves of it.
        wake = start + timedelta(hours=12)
        day = wake.date().isoformat()
        result.days.setdefault(day, wake.replace(hour=0, minute=0, second=0))
        result.stages.setdefault((day, source), []).append((to_ms(start), to_ms(end), STAGES[attrs["value"]]))
        if attrs["value"] in ASLEEP:
            minutes = (end - start) / timedelta(minutes=1)
            result.sleep[day, source] = result.sleep.get((day, source), 0) + minutes


def _best(totals: dict[tuple[str, str], float]) -> dict[str, float]:
    best: dict[str, float] = {}
    for (day, _source), total in totals.items():
        best[day] = max(best.get(day, 0), total)
    return best


def daily(person_id: str, result: Result) -> list[Measurement]:
    """One steps row per day and one sleep row per night."""
    rows = []
    for metric, totals in (("steps", result.steps), ("sleep_session", result.sleep)):
        for day, total in _best(totals).items():
            rows.append(
                Measurement(
                    id=f"{SOURCE}_{person_id[:8]}_{metric}_{day}",
                    metric=metric,
                    value=round(total),
                    measured_at=result.days[day],
                    source=SOURCE,
                    person_id=person_id,
                    extra={"daily": True},
                )
            )
    return rows


def nights(result: Result) -> dict[str, tuple[str, list[tuple[int, int, str]]]]:
    """Per night, the stages of the source that slept longest, when that source knows stages."""
    best: dict[str, tuple[float, str]] = {}
    for (day, source), total in result.sleep.items():
        if total > best.get(day, (0, ""))[0]:
            best[day] = (total, source)
    found = {}
    for day, (_total, source) in best.items():
        segments = sorted(result.stages.get((day, source), []))
        if any(stage in ("core", "deep", "rem") for *_, stage in segments):
            found[day] = (source, segments)
    return found


def export_member(archive: zipfile.ZipFile) -> zipfile.ZipInfo:
    """The main XML of the export, whatever the folder is called in the phone's language."""
    for info in archive.infolist():
        name = info.filename.rsplit("/", 1)[-1]
        if name.endswith(".xml") and not name.endswith("_cda.xml") and info.file_size > 0:
            with archive.open(info) as handle:
                if b"<HealthData" in handle.read(65536):
                    return info
    raise ValueError("no Apple Health export.xml in this archive")


def parse(
    path: str,
    person_id: str,
    on_batch: Callable[[Result], None],
    on_progress: Callable[[float], None],
    batch: int = 20000,
) -> Result:
    """Stream the export, handing over full batches; return the daily totals at the end."""
    with zipfile.ZipFile(path) as archive:
        info = export_member(archive)
        with archive.open(info) as raw:
            counting = _Counting(raw)
            result = Result()
            depth = 0
            root = None
            for event, element in ET.iterparse(counting, events=("start", "end")):
                if event == "start":
                    if root is None:
                        root = element
                    depth += 1
                    continue
                depth -= 1
                # Records inside a correlation or a workout are repeated at the top level.
                if depth == 1:
                    if element.tag == "Record":
                        _record(person_id, element.attrib, result)
                    root.clear()
                    if len(result.measurements) + len(result.heart_rate) >= batch:
                        on_batch(Result(result.measurements, result.heart_rate))
                        result.measurements, result.heart_rate = [], []
                        on_progress(counting.done / info.file_size)
            on_batch(Result(result.measurements, result.heart_rate))
            on_progress(1.0)
    return result
