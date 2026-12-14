"""Read an Apple Health export (the zip from the Health app) into Local Health measurements.

The export is one XML file that can exceed 2 GB once unzipped: it is parsed as a stream and
never loaded whole. Heart rate and the day counters (steps, energy, distance, floors) go to
dense series, one per app and device model. Daily totals and nightly sleep are also summed per
app and model, and the daily row keeps the largest total (iPhone and Watch both count the same
steps). Every app's sleep stages are kept, in-bed time included.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import hashlib
import re
from typing import IO
import xml.etree.ElementTree as ET
import zipfile

from ..core import sources
from ..core.model import COUNTERS, METRICS, Measurement, on_scale
from ..core.store import Store, to_ms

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
    "LeanBodyMass": ("lean_body_mass", 1),
    "BodyMassIndex": ("bmi", 1),
    "Height": ("height", 1),
    "AppleSleepingWristTemperature": ("wrist_temperature", 1),
    "AppleSleepingBreathingDisturbances": ("breathing_disturbances", 1),
    "WalkingHeartRateAverage": ("walking_heart_rate", 1),
}
# Apple type summed per day: metric
DAILY = {
    "StepCount": "steps",
    "ActiveEnergyBurned": "active_energy",
    "DistanceWalkingRunning": "distance",
    "FlightsClimbed": "floors",
}
STAGES = {
    "HKCategoryValueSleepAnalysisAwake": "awake",
    "HKCategoryValueSleepAnalysisAsleepREM": "rem",
    "HKCategoryValueSleepAnalysisAsleepCore": "core",
    "HKCategoryValueSleepAnalysisAsleepDeep": "deep",
    "HKCategoryValueSleepAnalysisAsleep": "asleep",
    "HKCategoryValueSleepAnalysisAsleepUnspecified": "asleep",
    "HKCategoryValueSleepAnalysisInBed": "inbed",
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
    if unit == "lb":
        return value * 0.45359237
    if unit == "degF":
        return (value - 32) / 1.8
    if unit == "mi":
        return value * 1.609344
    if unit == "kJ":
        return value / 4.184
    if unit in ("m", "in") and kind == "Height":
        return value * (100 if unit == "m" else 2.54)
    return value * DISCRETE[kind][1] if kind in DISCRETE else value


@dataclass
class Result:
    measurements: list[Measurement] = field(default_factory=list)
    # (metric, app): [(time, value, duration in ms)], heart rate and day counter samples
    samples: dict[tuple[str, str], list[tuple[datetime, float, int]]] = field(default_factory=dict)
    pending: int = 0
    # (metric, app) with samples anywhere in the export
    seen: set[tuple[str, str]] = field(default_factory=set)
    # metric: {(local day, source): total}
    totals: dict[str, dict[tuple[str, str], float]] = field(default_factory=dict)
    sleep: dict[tuple[str, str], float] = field(default_factory=dict)
    days: dict[str, datetime] = field(default_factory=dict)
    # (night, source): [(start ms, end ms, stage)]
    stages: dict[tuple[str, str], list[tuple[int, int, str]]] = field(default_factory=dict)
    # Apple types left out: name: count
    skipped: dict[str, int] = field(default_factory=dict)
    # app: {device model, "" for none: (manufacturer, kind)}, for what is kept
    writers: dict[str, dict[str, tuple[str, str]]] = field(default_factory=dict)
    # first and last start time of what is kept
    span: list[datetime] = field(default_factory=list)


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


def _skip(result: Result, name: str) -> None:
    for prefix in ("HKCategoryTypeIdentifier", "HKDataType", "HKQuantityTypeIdentifier"):
        name = name.removeprefix(prefix)
    result.skipped[name] = result.skipped.get(name, 0) + 1


_FIELD = re.compile(r"(\w+):([^,>]*)")
# Apple names every iPhone "iPhone" in a record's device, whatever the model.
_PHONE_MODELS = {"iPhone"}
# Apps that write without naming a device although a device of theirs measured.
_DEVICE_APPS = {"Braun Family Care", "Fossil Hybrid", "iHealth", "Omron Connect", "Garmin Connect"}


def apple_device(text: str | None) -> tuple[str, str] | None:
    """(manufacturer, model) of a record's `device` description, if it has a model."""
    if not text:
        return None
    fields = {key: value.strip() for key, value in _FIELD.findall(text)}
    model = fields.get("model", "")
    # Accessories such as headphones carry a hexadecimal product id instead of a model.
    if not model or model.startswith("0x"):
        return None
    if " via " in fields.get("name", ""):
        # A device the writing app relayed or computed from, not one that measured.
        return fields.get("manufacturer", ""), f"{model} ({fields['name']})"
    return fields.get("manufacturer", ""), model


def _kind(app: str, model: str) -> str:
    if not model:
        return sources.DEVICE if app in _DEVICE_APPS else sources.APP
    if model in _PHONE_MODELS:
        return sources.PHONE
    return sources.APP if " via " in model else sources.DEVICE


def _writer(result: Result, attrs: dict[str, str]) -> tuple[str, str]:
    """(app, key): the app, and the app with its device model when the record names one."""
    app = attrs.get("sourceName", "")
    manufacturer, model = apple_device(attrs.get("device")) or ("", "")
    result.writers.setdefault(app, {})[model] = (manufacturer, _kind(app, model))
    start = apple_time(attrs["startDate"])
    result.span = [min(result.span[0], start), max(result.span[1], start)] if result.span else [start, start]
    return app, f"{app}/{model}" if model else app


def _record(person_id: str, attrs: dict[str, str], result: Result) -> None:
    kind = attrs.get("type", "")
    if kind.startswith(_HK) and kind[len(_HK) :] not in (*DISCRETE, *DAILY, "HeartRate"):
        _skip(result, kind[len(_HK) :])
        return
    if kind.startswith(_HK):
        kind = kind[len(_HK) :]
        try:
            value = float(attrs["value"])
        except (KeyError, ValueError):
            return
        app, source = _writer(result, attrs)
        if kind == "HeartRate":
            # Some sources average beats into fractions; the series keeps the metric's resolution.
            _sample(result, "heart_rate", source, apple_time(attrs["startDate"]), value)
        elif kind in DAILY:
            start = apple_time(attrs["startDate"])
            value = convert(kind, attrs.get("unit"), value)
            day = start.date().isoformat()
            result.days.setdefault(day, start.replace(hour=0, minute=0, second=0))
            totals = result.totals.setdefault(DAILY[kind], {})
            totals[day, source] = totals.get((day, source), 0) + value
            # The interval it was counted over: where two devices overlap, it says how much.
            span = round((apple_time(attrs["endDate"]) - start).total_seconds() * 1000)
            _sample(result, DAILY[kind], source, start, value, min(max(span, 0), 2**31 - 1))
        elif kind in DISCRETE:
            metric = DISCRETE[kind][0]
            result.measurements.append(
                Measurement(
                    # The app, not the model: ids stay those of imports that did not read models.
                    id=_id(person_id, kind, attrs["startDate"], attrs["value"], app),
                    metric=metric,
                    value=convert(kind, attrs.get("unit"), value),
                    measured_at=apple_time(attrs["startDate"]),
                    source=SOURCE,
                    person_id=person_id,
                    extra={k: v for k, v in (("app", app), ("device", source[len(app) + 1 :])) if v},
                )
            )
    elif kind == "HKCategoryTypeIdentifierSleepAnalysis" and attrs.get("value") in STAGES:
        _app, source = _writer(result, attrs)
        start, end = apple_time(attrs["startDate"]), apple_time(attrs["endDate"])
        # Sleep runs noon to noon: a night belongs to the day one wakes up, both halves of it.
        wake = start + timedelta(hours=12)
        day = wake.date().isoformat()
        result.days.setdefault(day, wake.replace(hour=0, minute=0, second=0))
        result.stages.setdefault((day, source), []).append((to_ms(start), to_ms(end), STAGES[attrs["value"]]))
        if attrs["value"] in ASLEEP:
            minutes = (end - start) / timedelta(minutes=1)
            result.sleep[day, source] = result.sleep.get((day, source), 0) + minutes
    else:
        _skip(result, kind)


def _sample(result: Result, metric: str, source: str, at: datetime, value: float, duration: int = 0) -> None:
    result.samples.setdefault((metric, source), []).append((at, on_scale(metric, value), duration))
    result.seen.add((metric, source))
    result.pending += 1


def _best(totals: dict[tuple[str, str], float]) -> dict[str, tuple[float, str]]:
    """The largest total of each day, with the app (and model) that counted it."""
    best: dict[str, tuple[float, str]] = {}
    for (day, source), total in totals.items():
        if total > best.get(day, (0, ""))[0]:
            best[day] = (total, source)
    return best


def daily(person_id: str, result: Result) -> list[Measurement]:
    """One row per day for each daily total, and one sleep row per night."""
    rows = []
    for metric, totals in (*result.totals.items(), ("sleep_session", result.sleep)):
        scale = METRICS[metric].scale
        for day, (total, source) in _best(totals).items():
            app, _, model = source.partition("/")
            rows.append(
                Measurement(
                    id=f"{SOURCE}_{person_id[:8]}_{metric}_{day}",
                    metric=metric,
                    value=round(total * scale) / scale,
                    measured_at=result.days[day],
                    source=SOURCE,
                    person_id=person_id,
                    extra={"daily": True, "app": app, **({"device": model} if model else {})},
                )
            )
    return rows


def nights(result: Result) -> dict[tuple[str, str], list[tuple[int, int, str]]]:
    """Every app's stages, by night and app."""
    return {key: sorted(segments) for key, segments in result.stages.items()}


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
                    elif element.tag not in ("Me", "ExportDate", "Correlation"):
                        _skip(result, element.tag)
                    root.clear()
                    if len(result.measurements) + result.pending >= batch:
                        on_batch(Result(result.measurements, result.samples))
                        result.measurements, result.samples, result.pending = [], {}, 0
                        on_progress(counting.done / info.file_size)
            on_batch(Result(result.measurements, result.samples))
            on_progress(1.0)
    return result


def load(
    store: Store,
    path: str,
    person_id: str,
    progress: Callable[[float], None],
    counts: dict[str, int],
) -> dict[str, int]:
    """Import an export for one person, counting what is added per metric; returns the types
    left out, with their number of records."""

    def on_batch(batch: Result) -> None:
        for m in store.add_measurements(batch.measurements, refresh_extra=True):
            counts[m.metric] = counts.get(m.metric, 0) + 1
        for (metric, app), samples in batch.samples.items():
            store.add_samples(store.series_id(person_id, metric, f"{SOURCE}/{app}"), samples)
            counts[metric] = counts.get(metric, 0) + len(samples)

    result = parse(path, person_id, on_batch, progress)
    rows = daily(person_id, result)
    for m in rows:
        if store.put_daily(m):
            counts[m.metric] = counts.get(m.metric, 0) + 1
    # Days inside the export's span that it no longer has come from an earlier import;
    # days outside it are kept, an export from a new phone may hold only recent months.
    if result.days:
        span = (min(result.days.values()), max(result.days.values()))
        for metric in (*DAILY.values(), "sleep_session"):
            keep = {m.id for m in rows if m.metric == metric}
            store.drop_daily_except(person_id, SOURCE, metric, keep, span)
    for (night, app), segments in nights(result).items():
        store.put_sleep(person_id, night, f"{SOURCE}/{app}", segments)
    store.put_sources(sources.resolve(SOURCE, result.writers))
    if result.span:
        store.drop_legacy(person_id, SOURCE, result.writers, *result.span)
    for metric in COUNTERS:
        store.refresh_totals(person_id, metric)
    # Imports before 0.2.0b8 kept heart rate in one series without the app; this one has it.
    if any(metric == "heart_rate" for metric, _app in result.seen):
        store.drop_series(person_id, "heart_rate", SOURCE)
    return dict(sorted(result.skipped.items(), key=lambda item: -item[1]))
