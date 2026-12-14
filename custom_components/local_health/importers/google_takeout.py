"""Read a Google Takeout export of Google Health (Fitbit) into Local Health.

The zip holds a folder of CSV files per data type, split by month. Every row names its data
source: a tracker, the Google Health app computing from the trackers, or an app relayed from
Apple Health ("<name> Health Kit"). Heart rate, SpO2, skin temperature, HRV and the day counters
go to dense series; daily values and spot readings to measurements; sleep to its stages.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
import csv
from datetime import date, datetime, time, timedelta, timezone
import hashlib
import io
import re
from typing import Any
import zipfile

from ..core import sources
from ..core.model import COUNTERS, Measurement, on_scale
from ..core.store import Store, to_ms

SOURCE = "google_takeout"
_ACTIVITY = "/Physical Activity_GoogleData/"
_FITNESS = "/Health Fitness Data_GoogleData/"
# The app that computes values from the trackers, and the suffix of what Apple Health relays.
_APP = "Google Health App"
_RELAY = " Health Kit"

# Folder: (column, metric, factor to the metric's unit); one sample per row.
SERIES = {
    "Heart Rate": ("beats per minute", "heart_rate", 1),
    "Oxygen Saturation": ("oxygen saturation percentage", "spo2", 1),
    "Body Temperature": ("temperature celsius", "skin_temperature", 1),
    "Heart Rate Variability": ("root mean square of successive differences milliseconds", "hrv_rmssd", 1),
    "Steps": ("steps", "steps", 1),
    "Distance": ("distance", "distance", 0.001),
    "Floors": ("floors", "floors", 1),
    "Active Energy Burned": ("Kilocalories", "active_energy", 1),
}
# Metric: the value a tracker writes for a minute it could not measure. Fitbit's SpO2 is exactly
# 50 then (no 49 or 51 ever, many at the start and end of a night); its own averages leave it out.
NOT_MEASURED = {"spo2": 50.0}
# Folder: (column, metric, factor); one reading per row.
SPOT = {
    "Weight": ("weight grams", "weight", 0.001),
    "Height": ("height millimeters", "height", 0.1),
    "Core Body Temperature": ("temperature celsius", "body_temperature", 1),
    "Respiratory Rate": ("breaths per minute", "respiratory_rate", 1),
    "Daily Respiratory Rate": ("breaths per minute", "respiratory_rate", 1),
    "Daily Sleep Temperature Derivations": ("nightly temperature celsius", "wrist_temperature", 1),
}
# Folder: (column, metric); one value per day.
DAY_VALUES = {
    "Daily Resting Heart Rate": ("beats per minute", "resting_heart_rate"),
    "Daily Readiness": ("score", "readiness"),
}
# Folder: {column: metric}; per-minute amounts summed per local day.
DAY_SUMS = {
    "Cardio Load": {"total": "cardio_load"},
    "Active Minutes": {
        "light": "activity_light",
        "moderate": "activity_moderate",
        "very": "activity_vigorous",
    },
    "Calories": {"calories": "total_energy"},
}
ZONES = {"FAT_BURN": "zone_fat_burn", "CARDIO": "zone_cardio", "PEAK": "zone_peak"}
STAGES = {
    "LIGHT": "core",
    "DEEP": "deep",
    "REM": "rem",
    "AWAKE": "awake",
    "ASLEEP": "asleep",
    "RESTLESS": "awake",
}
_SLEEP_FILES = (
    "UserSleeps",
    "UserSleepStages",
    "UserSleepScores",
    "User3rdPartySleepAttributes",
    "PairedDevices",
)
_BATCH = 50000


def _id(person_id: str, *parts: str) -> str:
    return f"{SOURCE}_{person_id[:8]}_" + hashlib.sha1("|".join(parts).encode()).hexdigest()[:16]


def _time(text: str) -> datetime:
    """'2026-05-01T00:13:05.512702Z' or '2026-06-08' (UTC) to an aware datetime."""
    moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _offset(text: str) -> timezone:
    sign = -1 if text.startswith("-") else 1
    hours, minutes = text.lstrip("+-").split(":")
    return timezone(sign * timedelta(hours=int(hours), minutes=int(minutes)))


def _name(path: str) -> str:
    """The data type a file holds: its folder, or its name without the month or the part."""
    if _ACTIVITY in path:
        return path.split(_ACTIVITY, 1)[1].split("/", 1)[0]
    stem = path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    return re.sub(r"[-_ ]?\d{4}-\d{2}(-\d{2})?$|_?\d+$", "", stem)


def kind_of(name: str, paired: list[str]) -> tuple[str, str]:
    """(family, kind) of a data source. The app computes from the trackers: with a single
    tracker paired, what it computes is that tracker's."""
    if name.endswith(_RELAY):
        writer = name.removesuffix(_RELAY)
        return writer, sources.PHONE if writer == "Phone" else sources.APP
    if name == _APP:
        return (
            (sources.family_of("Google", paired[0]), sources.DEVICE)
            if len(paired) == 1
            else (_APP, sources.APP)
        )
    return sources.family_of("Google", name), sources.DEVICE


class _Import:
    def __init__(
        self, store: Store, archive: zipfile.ZipFile, person_id: str, counts: dict[str, int]
    ) -> None:
        self.store = store
        self.archive = archive
        self.person_id = person_id
        self.counts = counts
        self.tz = store._tz
        self.paired = [
            r["device_name"] for r in self.rows(self.files("PairedDevices")) if r.get("device_name")
        ]
        self.origins: dict[str, str] = {}
        self.samples: dict[tuple[str, str], list[tuple[datetime, float, int]]] = {}
        self.pending = 0
        self.not_measured: dict[str, int] = {}

    def files(self, name: str) -> list[str]:
        return sorted(n for n in self.archive.namelist() if n.endswith(".csv") and _name(n) == name)

    def rows(self, names: list[str]) -> Iterator[dict[str, str]]:
        for n in names:
            with self.archive.open(n) as raw:
                yield from csv.DictReader(io.TextIOWrapper(raw, "utf-8", newline=""))

    def origin(self, name: str) -> str:
        """The origin of a data source, its family and kind recorded before its first sample:
        series of one family share hours by family."""
        name = name.replace("\xa0", " ").strip() or "Unknown"
        if name not in self.origins:
            self.origins[name] = f"{SOURCE}/{name}"
            self.store.put_sources({self.origins[name]: kind_of(name, self.paired)})
        return self.origins[name]

    def count(self, metric: str, n: int = 1) -> None:
        self.counts[metric] = self.counts.get(metric, 0) + n

    def day_start(self, day: date) -> datetime:
        return datetime.combine(day, time(), self.tz)

    def daily(self, metric: str, day: date, value: float, origin: str) -> None:
        m = Measurement(
            id=_id(self.person_id, metric, day.isoformat(), origin),
            metric=metric,
            value=value,
            measured_at=self.day_start(day),
            source=SOURCE,
            person_id=self.person_id,
            extra={"daily": True, "app": origin.removeprefix(f"{SOURCE}/")},
        )
        if self.store.put_daily(m):
            self.count(metric)

    def flush(self) -> None:
        for (metric, origin), samples in self.samples.items():
            self.store.add_samples(self.store.series_id(self.person_id, metric, origin), samples)
            self.count(metric, len(samples))
        self.samples, self.pending = {}, 0

    def series(self, folder: str, column: str, metric: str, factor: float) -> None:
        spot = []
        for r in self.rows(self.files(folder)):
            value = float(r[column]) * factor
            if NOT_MEASURED.get(metric) == value:
                self.not_measured[folder] = self.not_measured.get(folder, 0) + 1
                continue
            name = r.get("data source", "")
            # A relayed spot reading (SpO2, temperature) is a reading: it meets its copy from
            # an Apple Health import there. Heart rate and counters stay series.
            if name.endswith(_RELAY) and metric != "heart_rate" and metric not in COUNTERS:
                spot.append(self.spot(metric, r["timestamp"], value, name))
                continue
            # Amounts of nothing cover nothing: a minute without steps adds no sample.
            if metric in COUNTERS and not value:
                continue
            # Trackers and the app count per minute; relayed rows only have their start.
            duration = 0 if name.endswith(_RELAY) or metric not in COUNTERS else 60000
            sample = (_time(r["timestamp"]), on_scale(metric, value), duration)
            self.samples.setdefault((metric, self.origin(name)), []).append(sample)
            self.pending += 1
            if self.pending >= _BATCH:
                self.flush()
        self.flush()
        self.measurements(spot)

    def spot(self, metric: str, timestamp: str, value: float, name: str) -> Measurement:
        origin = self.origin(name)
        return Measurement(
            id=_id(self.person_id, metric, timestamp, origin),
            metric=metric,
            value=value,
            measured_at=_time(timestamp),
            source=SOURCE,
            person_id=self.person_id,
            extra={"app": origin.removeprefix(f"{SOURCE}/")},
        )

    def spots(self) -> None:
        self.measurements(
            [
                self.spot(metric, r["timestamp"], float(r[column]) * factor, r["data source"])
                for folder, (column, metric, factor) in SPOT.items()
                for r in self.rows(self.files(folder))
                if r[column] not in ("", "NaN")
            ]
        )

    def day_values(self, folder: str, column: str, metric: str) -> None:
        # A day can be listed twice, recomputed: the last row is the app's value.
        values = {
            (date.fromisoformat(r["timestamp"][:10]), self.origin(r["data source"])): float(r[column])
            for r in self.rows(self.files(folder))
            if r[column] not in ("", "NaN")
        }
        for (day, origin), value in values.items():
            self.daily(metric, day, value, origin)

    def measurements(self, found: list[Measurement]) -> None:
        for m in self.store.add_measurements(found, refresh_extra=True):
            self.count(m.metric)

    def day_sums(self, folder: str, columns: dict[str, str]) -> None:
        # (metric, origin): {local day: [sum, first value, varies]}
        days: dict[tuple[str, str], dict[date, list[Any]]] = {}
        for r in self.rows(self.files(folder)):
            day = _time(r["timestamp"]).astimezone(self.tz).date()
            origin = self.origin(r.get("data source", ""))
            for column, metric in columns.items():
                value = float(r[column] or 0)
                d = days.setdefault((metric, origin), {}).setdefault(day, [0.0, value, False])
                d[0] += value
                d[2] = d[2] or value != d[1]
        for (metric, origin), by_day in days.items():
            for day, (total, _first, varies) in sorted(by_day.items()):
                # Without a tracker, the app fills every minute with the basal rate: a day
                # whose minutes are all alike was estimated, not measured.
                if metric == "total_energy" and not varies:
                    continue
                self.daily(metric, day, round(total, 1), origin)

    def zones(self) -> None:
        days: dict[tuple[str, date], dict[str, float]] = {}
        for r in self.rows(self.files("Active Zone Minutes")):
            if (metric := ZONES.get(r["heart rate zone"])) is None:
                continue
            key = (self.origin(r["data source"]), _time(r["timestamp"]).astimezone(self.tz).date())
            totals = days.setdefault(key, {})
            minutes = float(r["total minutes"])
            totals[metric] = totals.get(metric, 0) + minutes
            totals["zone_minutes"] = totals.get("zone_minutes", 0) + minutes
        for (origin, day), totals in sorted(days.items()):
            for metric, total in totals.items():
                self.daily(metric, day, total, origin)

    def sleep(self) -> None:
        relayed = {
            r["sleep_id"]: r["data_source"].split(",", 1)[0] + _RELAY
            for r in self.rows(self.files("User3rdPartySleepAttributes"))
        }
        # (night, origin): [(rank, sleep row)]; the app's newer algorithm wins over the older.
        chosen: dict[tuple[str, str], list[tuple[int, dict[str, str]]]] = {}
        for r in self.rows(self.files("UserSleeps")):
            start = _time(r["sleep_start"]).astimezone(_offset(r["start_utc_offset"]))
            # Sleep runs noon to noon: a night belongs to the day one wakes up.
            night = (start + timedelta(hours=12)).date().isoformat()
            derived = r["data_source"] == "DERIVED"
            origin = self.origin(_APP if derived else relayed.get(r["sleep_id"], "Unknown" + _RELAY))
            rank = int(r["algorithm_version"].rsplit("_v", 1)[1]) if "_v" in r["algorithm_version"] else 0
            kept = chosen.setdefault((night, origin), [])
            if kept and rank > kept[0][0]:
                kept.clear()
            if not kept or rank == kept[0][0]:
                kept.append((rank, r))
        sleeps = {r["sleep_id"]: key for key, kept in chosen.items() for _, r in kept}
        stages: dict[tuple[str, str], list[tuple[int, int, str]]] = {}
        for r in self.rows(self.files("UserSleepStages")):
            if (key := sleeps.get(r["sleep_id"])) and (stage := STAGES.get(r["sleep_stage_type"])):
                stages.setdefault(key, []).append(
                    (to_ms(_time(r["sleep_stage_start"])), to_ms(_time(r["sleep_stage_end"])), stage)
                )
        for (night, origin), segments in stages.items():
            self.store.put_sleep(self.person_id, night, origin, sorted(segments))
        for (night, origin), kept in chosen.items():
            asleep = sum(float(r["minutes_asleep"] or 0) for _, r in kept)
            if asleep:
                self.daily("sleep_session", date.fromisoformat(night), asleep, origin)
        scores: dict[tuple[str, str], float] = {}
        for r in self.rows(self.files("UserSleepScores")):
            if (key := sleeps.get(r["sleep_id"])) and float(r["overall_score"] or 0) > 0:
                scores[key] = max(scores.get(key, 0), float(r["overall_score"]))
        for (night, origin), score in scores.items():
            self.daily("sleep_score", date.fromisoformat(night), round(score), origin)


def is_takeout(archive: zipfile.ZipFile) -> bool:
    return any(_ACTIVITY in n for n in archive.namelist())


def load(
    store: Store,
    path: str,
    person_id: str,
    progress: Callable[[float], None],
    counts: dict[str, int],
) -> dict[str, int]:
    """Import an export for one person, counting what is added per metric; returns the data
    types left out, with their number of rows."""
    with zipfile.ZipFile(path) as archive:
        if not is_takeout(archive):
            raise ValueError("no Google Health data in this archive")
        job = _Import(store, archive, person_id, counts)
        steps: list[Callable[[], None]] = [
            *(lambda f=f, a=a: job.series(f, *a) for f, a in SERIES.items()),
            job.spots,
            *(lambda f=f, a=a: job.day_values(f, *a) for f, a in DAY_VALUES.items()),
            *(lambda f=f, c=c: job.day_sums(f, c) for f, c in DAY_SUMS.items()),
            job.zones,
            job.sleep,
        ]
        for i, step in enumerate(steps):
            step()
            progress((i + 1) / (len(steps) + 1))
        read = {*SERIES, *SPOT, *DAY_VALUES, *DAY_SUMS, "Active Zone Minutes", *_SLEEP_FILES}
        skipped: dict[str, int] = {}
        for n in archive.namelist():
            if n.endswith(".csv") and (name := _name(n)) not in read:
                with archive.open(n) as raw:
                    skipped[name] = skipped.get(name, 0) + max(sum(1 for _ in raw) - 1, 0)
            elif n.endswith(".json"):
                skipped[_name(n)] = skipped.get(_name(n), 0) + 1
        for folder, count in job.not_measured.items():
            skipped[f"{folder}, not measured"] = count
    for metric in COUNTERS:
        store.refresh_totals(person_id, metric)
    progress(1.0)
    return dict(sorted(skipped.items(), key=lambda item: -item[1]))
