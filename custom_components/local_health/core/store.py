"""SQLite store: persons, discrete measurements, dense series and the change log.

Synchronous and thread-safe; Home Assistant code calls it from the executor.
Times are stored as integer milliseconds since the epoch, UTC.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime, timedelta, tzinfo
import json
from pathlib import Path
import sqlite3
import threading
import time
from typing import Any
import uuid

from . import duplicates, series, trends
from .admin import DataAdmin
from .ranking import Ranking
from .migrations import MIGRATIONS
from .series import from_ms, to_ms
from .model import COUNTERS, DAILY, METRICS, Measurement, sample_scale

# Day counter series hold the detail behind a daily row, not readings of their own.
_NOT_COUNTER = "s.metric NOT IN (" + ",".join(f"'{m}'" for m in COUNTERS) + ")"


class Store(DataAdmin, Ranking):
    def __init__(self, path: Path | str, tz: tzinfo = UTC) -> None:
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._paused = False
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.execute("PRAGMA foreign_keys=ON")
        self._tz = tz
        self._migrate()

    def _migrate(self) -> None:
        version = self._db.execute("PRAGMA user_version").fetchone()[0]
        for number, script in enumerate(MIGRATIONS[version:], start=version + 1):
            with self._transaction():
                for statement in script.split(";"):
                    if statement.strip():
                        self._db.execute(statement)
                self._db.execute(f"PRAGMA user_version={number}")
        if 0 < version < 4 <= len(MIGRATIONS):
            # Version 4 freed most minute means; give the space back once.
            self._db.execute("VACUUM")

    def _transaction(self):
        db = self._db

        class _Transaction:
            def __enter__(self):
                db.execute("BEGIN IMMEDIATE")

            def __exit__(self, kind, *_):
                db.execute("COMMIT" if kind is None else "ROLLBACK")

        return _Transaction()

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def pause(self) -> None:
        """Fold the WAL into the main file and hold every write until resume()."""
        # shortcut: writers block in their executor thread during a backup;
        # buffer them once sources write often
        self._lock.acquire()
        self._paused = True
        self._db.execute("PRAGMA wal_checkpoint(TRUNCATE)")

    def resume(self) -> None:
        if self._paused:
            self._paused = False
            self._lock.release()

    def _log(self, operation: str, target: str, before: Any, after: Any) -> None:
        self._db.execute(
            "INSERT INTO changes (at, operation, target, before, after) VALUES (?, ?, ?, ?, ?)",
            (int(time.time() * 1000), operation, target, json.dumps(before), json.dumps(after)),
        )

    # Persons

    def add_person(self, name: str, ha_person: str | None = None) -> str:
        person_id = uuid.uuid4().hex
        with self._lock, self._transaction():
            self._db.execute(
                "INSERT INTO persons (id, name, ha_person) VALUES (?, ?, ?)", (person_id, name, ha_person)
            )
            self._log("add_person", person_id, None, {"name": name, "ha_person": ha_person})
        return person_id

    def merge_person(self, source: str, target: str) -> None:
        """Move everything of one person onto another, then delete the first."""
        with self._lock, self._transaction():
            if self._db.execute("SELECT 1 FROM series WHERE person_id = ?", (source,)).fetchone():
                # shortcut: dense series would need their blocks merged; refused until someone needs it.
                raise ValueError("cannot merge a person who has dense series")
            row = self._db.execute("SELECT * FROM persons WHERE id = ?", (source,)).fetchone()
            if row is None:
                raise KeyError(source)
            self._db.execute("UPDATE measurements SET person_id = ? WHERE person_id = ?", (target, source))
            self._db.execute("UPDATE links SET person_id = ? WHERE person_id = ?", (target, source))
            self._db.execute("DELETE FROM persons WHERE id = ?", (source,))
            self._log("merge_person", source, dict(row), target)

    def link_person(self, person_id: str, ha_person: str | None) -> None:
        with self._lock, self._transaction():
            before = self._db.execute("SELECT ha_person FROM persons WHERE id = ?", (person_id,)).fetchone()
            if before is None:
                raise KeyError(person_id)
            self._db.execute("UPDATE persons SET ha_person = ? WHERE id = ?", (ha_person, person_id))
            self._log("link_person", person_id, before[0], ha_person)

    def rename_person(self, person_id: str, name: str) -> None:
        with self._lock, self._transaction():
            before = self._db.execute("SELECT name FROM persons WHERE id = ?", (person_id,)).fetchone()
            if before is None:
                raise KeyError(person_id)
            self._db.execute("UPDATE persons SET name = ? WHERE id = ?", (name, person_id))
            self._log("rename_person", person_id, before[0], name)

    def set_body(self, person_id: str, height: float | None, birth_date: str | None, sex: str | None) -> None:
        """Set a person's height (cm), birth date (ISO) and sex ("male" or "female")."""
        with self._lock, self._transaction():
            before = self._db.execute(
                "SELECT height, birth_date, sex FROM persons WHERE id = ?", (person_id,)
            ).fetchone()
            if before is None:
                raise KeyError(person_id)
            self._db.execute(
                "UPDATE persons SET height = ?, birth_date = ?, sex = ? WHERE id = ?",
                (height, birth_date, sex, person_id),
            )
            self._log("set_body", person_id, dict(before), [height, birth_date, sex])

    def person_for_ha(self, ha_person: str, name: str) -> str:
        """The internal id of an HA person, created on first use."""
        with self._lock:
            row = self._db.execute("SELECT id FROM persons WHERE ha_person = ?", (ha_person,)).fetchone()
        return row[0] if row else self.add_person(name, ha_person)

    def persons(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(row) for row in self._db.execute("SELECT * FROM persons ORDER BY name")]

    # Discrete measurements

    def add_measurements(
        self, measurements: Iterable[Measurement], refresh_extra: bool = False
    ) -> list[Measurement]:
        """Store new measurements and return those that were not already stored; with
        refresh_extra, a stored one takes the new extra fields (a reimport that knows more)."""
        now = to_ms(datetime.now(UTC))
        added = []
        with self._lock, self._transaction():
            for m in measurements:
                stored = self._db.execute("SELECT 1 FROM measurements WHERE id = ?", (m.id,)).fetchone()
                if not stored and self._copy_of(m):
                    continue
                cursor = self._db.execute(
                    "INSERT OR IGNORE INTO measurements VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        m.id,
                        m.person_id,
                        m.metric,
                        m.value,
                        m.unit,
                        to_ms(m.measured_at),
                        to_ms(m.received_at) if m.received_at else now,
                        m.source,
                        m.device_id,
                        m.session_id,
                        json.dumps(m.extra) if m.extra else None,
                    ),
                )
                if cursor.rowcount:
                    added.append(m)
                elif refresh_extra and m.extra:
                    self._db.execute(
                        "UPDATE measurements SET extra = ? WHERE id = ?", (json.dumps(m.extra), m.id)
                    )
        return added

    def put_daily(self, measurement: Measurement) -> bool:
        """Store or update the one row of a daily value; return whether anything changed."""
        with self._lock, self._transaction():
            cursor = self._db.execute(
                "INSERT INTO measurements VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
                " ON CONFLICT(id) DO UPDATE SET value = excluded.value, measured_at = excluded.measured_at,"
                " received_at = excluded.received_at, extra = excluded.extra"
                " WHERE value != excluded.value OR measured_at != excluded.measured_at"
                " OR extra IS NOT excluded.extra",
                (
                    measurement.id,
                    measurement.person_id,
                    measurement.metric,
                    measurement.value,
                    measurement.unit,
                    to_ms(measurement.measured_at),
                    to_ms(datetime.now(UTC)),
                    measurement.source,
                    measurement.device_id,
                    measurement.session_id,
                    json.dumps(measurement.extra) if measurement.extra else None,
                ),
            )
        return cursor.rowcount > 0

    def put_session(self, measurement: Measurement, start: str) -> bool:
        """Store one session of a daily value made of sessions (a night and naps): its value is
        the session starting at start (ISO), on the day measurement is dated at. The day's value
        is the sum of its sessions; a session synced again replaces itself, and one seen on
        another day before (synced while still asleep) moves. Return whether anything changed."""
        entity_id = measurement.extra["entity_id"]
        at = to_ms(measurement.measured_at)
        changed = False
        with self._lock, self._transaction():
            rows = self._db.execute(
                "SELECT * FROM measurements WHERE person_id IS ? AND metric = ? AND source = ?"
                " AND measured_at BETWEEN ? AND ?",
                (
                    measurement.person_id,
                    measurement.metric,
                    measurement.source,
                    at - 3 * 86_400_000,
                    at + 86_400_000,
                ),
            ).fetchall()
            mine = None
            for row in rows:
                extra = json.loads(row["extra"]) if row["extra"] else {}
                if extra.get("entity_id") != entity_id:
                    continue
                if row["id"] == measurement.id:
                    mine = extra
                elif start in (sessions := extra.get("sessions", {})):
                    del sessions[start]
                    changed = True
                    if sessions:
                        self._db.execute(
                            "UPDATE measurements SET value = ?, extra = ? WHERE id = ?",
                            (sum(sessions.values()), json.dumps(extra), row["id"]),
                        )
                    else:
                        self._drop(row["id"], "move_session")
            # A row from before sessions were kept holds one unknown session: the new one replaces it.
            sessions = (mine or {}).get("sessions", {})
            if sessions.get(start) == measurement.value and not changed:
                return False
            sessions[start] = measurement.value
            extra = {**measurement.extra, "sessions": sessions}
            self._db.execute(
                "INSERT INTO measurements VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
                " ON CONFLICT(id) DO UPDATE SET value = excluded.value, received_at = excluded.received_at,"
                " extra = excluded.extra",
                (
                    measurement.id,
                    measurement.person_id,
                    measurement.metric,
                    sum(sessions.values()),
                    measurement.unit,
                    at,
                    to_ms(datetime.now(UTC)),
                    measurement.source,
                    measurement.device_id,
                    measurement.session_id,
                    json.dumps(extra),
                ),
            )
        return True

    def last_values(self) -> dict[str, float]:
        """The latest stored value of each linked entity, by entity id."""
        with self._lock:
            rows = self._db.execute(
                "SELECT json_extract(extra, '$.entity_id') AS entity_id, value, max(measured_at)"
                " FROM measurements WHERE json_extract(extra, '$.entity_id') IS NOT NULL"
                " GROUP BY json_extract(extra, '$.entity_id')"
            ).fetchall()
        return {row[0]: row[1] for row in rows}

    # Links to entities of other integrations

    def links(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(row) for row in self._db.execute("SELECT * FROM links")]

    def link(self, links: list[dict[str, Any]]) -> None:
        now = int(time.time() * 1000)
        with self._lock, self._transaction():
            for link in links:
                self._db.execute(
                    "INSERT OR REPLACE INTO links VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        link["entity_id"],
                        link["config_entry_id"],
                        link["platform"],
                        link["metric"],
                        link["person_id"],
                        int(link["daily"]),
                        now,
                    ),
                )
                self._log("link", link["entity_id"], None, link)

    def unlink(self, entity_ids: list[str]) -> None:
        """Stop collecting these entities; what was already stored stays."""
        with self._lock, self._transaction():
            for entity_id in entity_ids:
                row = self._db.execute("SELECT * FROM links WHERE entity_id = ?", (entity_id,)).fetchone()
                if row:
                    self._db.execute("DELETE FROM links WHERE entity_id = ?", (entity_id,))
                    self._log("unlink", entity_id, dict(row), None)

    def setting(self, key: str) -> str | None:
        with self._lock:
            row = self._db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def set_setting(self, key: str, value: str) -> None:
        with self._lock, self._transaction():
            self._db.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)", (key, value))

    def seen_entries(self) -> set[str]:
        with self._lock:
            return {row[0] for row in self._db.execute("SELECT config_entry_id FROM seen_entries")}

    def mark_seen(self, config_entry_ids: list[str]) -> None:
        with self._lock, self._transaction():
            self._db.executemany(
                "INSERT OR IGNORE INTO seen_entries VALUES (?)", [(i,) for i in config_entry_ids]
            )

    def measurements(
        self, person_id: str | None, metric: str, start: datetime, end: datetime
    ) -> list[Measurement]:
        with self._lock:
            rows = self._db.execute(
                "SELECT * FROM measurements WHERE person_id IS ? AND metric = ?"
                " AND measured_at >= ? AND measured_at < ? ORDER BY measured_at",
                (person_id, metric, to_ms(start), to_ms(end)),
            ).fetchall()
        return [_measurement(row) for row in rows]

    def points(
        self, person_id: str, metrics: list[str], since: datetime | None
    ) -> dict[str, list[list[float]]]:
        """[measured_at ms, value] of each metric for one person, oldest first, for charts."""
        marks = ",".join("?" * len(metrics))
        start = to_ms(since) if since else 0
        with self._lock:
            rows = self._db.execute(
                "SELECT person_id, metric, measured_at, value, source, extra FROM measurements"
                f" WHERE person_id = ? AND metric IN ({marks}) AND measured_at >= ? ORDER BY measured_at",
                (person_id, *metrics, start),
            ).fetchall()
            rows = self._counted_only([dict(r) for r in rows]) + self._totals(
                person_id, metrics, start, 2**62
            )
        result: dict[str, list[list[float]]] = {m: [] for m in metrics}
        for row in sorted(rows, key=lambda r: r["measured_at"]):
            result[row["metric"]].append([row["measured_at"], row["value"]])
        return result

    def last_value(self, person_id: str, metric: str) -> float | None:
        """A person's most recent discrete value of a metric."""
        with self._lock:
            row = self._db.execute(
                "SELECT value FROM measurements WHERE person_id = ? AND metric = ?"
                " ORDER BY measured_at DESC LIMIT 1",
                (person_id, metric),
            ).fetchone()
        return row[0] if row else None

    def latest(self) -> list[dict[str, Any]]:
        """The most recent measurement of each person and metric, dense series included."""
        with self._lock:
            last = self._db.execute(
                "SELECT person_id, metric, max(measured_at) AS at FROM measurements"
                " WHERE person_id IS NOT NULL GROUP BY person_id, metric"
            ).fetchall()
            rows = [
                dict(r)
                for p, m, at in last
                for r in self._db.execute(
                    "SELECT person_id, metric, value, unit, measured_at, source, extra FROM measurements"
                    " WHERE person_id = ? AND metric = ? AND measured_at >= ?",
                    (p, m, at - 36 * series.HOUR_MS if m in DAILY else at),
                )
            ]
            rows = self._counted_only(rows)
            rows += [r for r in self._totals(None, COUNTERS, 0, 2**62) if r["person_id"] is not None]
            # One index lookup per series: a join with max(hour) reads every block.
            dense = self._db.execute(
                "SELECT * FROM (SELECT s.person_id, s.metric, s.unit, s.scale,"
                " (SELECT data FROM blocks WHERE series_id = s.id ORDER BY hour DESC LIMIT 1) AS data"
                f" FROM series s WHERE s.person_id IS NOT NULL AND {_NOT_COUNTER}) WHERE data IS NOT NULL"
            ).fetchall()
        latest: dict[tuple[str, str], dict[str, Any]] = {}
        for r in rows:
            key = (r["person_id"], r["metric"])
            if key not in latest or latest[key]["measured_at"] < r["measured_at"]:
                latest[key] = {k: r[k] for k in ("person_id", "metric", "value", "unit", "measured_at")}
        for row in dense:
            ms, raw = series.decode(row["data"])[-1]
            known = latest.get((row["person_id"], row["metric"]))
            if known is None or known["measured_at"] < ms:
                latest[row["person_id"], row["metric"]] = {
                    "person_id": row["person_id"],
                    "metric": row["metric"],
                    "value": raw / row["scale"],
                    "unit": row["unit"],
                    "measured_at": ms,
                }
        return [{**r, "measured_at": from_ms(r["measured_at"]).isoformat()} for r in latest.values()]

    def dense_means(
        self, person_id: str, metric: str, since: datetime | None, bucket_ms: int
    ) -> list[list[float]]:
        """[bucket ms, mean] of a person's dense series of one metric, the best-ranked source of each
        hour; none for day counters, whose day totals are the chart."""
        if metric in COUNTERS:
            return []
        buckets: dict[int, list[float]] = {}
        for hour in self._ranked_hours(person_id, metric, to_ms(since) if since else 0, 2**62):
            b = buckets.setdefault(hour["hour"] - hour["hour"] % bucket_ms, [0.0, 0])
            b[0] += hour["mean"] * hour["count"]
            b[1] += hour["count"]
        return [[b, total / count] for b, (total, count) in sorted(buckets.items())]

    def dense_day(self, person_id: str, start: datetime, end: datetime) -> dict[str, list[float]]:
        """{metric: [last hour ms, mean]} of each dense series of a person between start and end,
        the best-ranked source of each hour; day counters aside, their totals are elsewhere."""
        with self._lock:
            metrics = [
                r[0]
                for r in self._db.execute(
                    f"SELECT DISTINCT s.metric FROM series s WHERE s.person_id = ? AND {_NOT_COUNTER}",
                    (person_id,),
                )
            ]
        found = {}
        for metric in metrics:
            if hours := self._ranked_hours(person_id, metric, to_ms(start), to_ms(end)):
                count = sum(h["count"] for h in hours)
                found[metric] = [hours[-1]["hour"], sum(h["mean"] * h["count"] for h in hours) / count]
        return found

    def _ranked_hours(
        self, person_id: str, metric: str, start: int, end: int, last: int | None = None
    ) -> list[dict[str, Any]]:
        """Hourly summaries of a dense series, oldest first, each from the best-ranked source that
        has that hour; with last, only the last hours that have one."""
        with self._lock:
            rank = self._ranker(person_id, metric)
            ids = self._db.execute(
                "SELECT count(*) FROM series WHERE person_id = ? AND metric = ?", (person_id, metric)
            ).fetchone()[0]
            rows = self._db.execute(
                "SELECT r.bucket AS hour, r.count, r.mean, r.min, r.max, s.source FROM rollups_hour r"
                " JOIN series s ON s.id = r.series_id WHERE s.person_id = ? AND s.metric = ?"
                " AND r.bucket >= ? AND r.bucket < ? ORDER BY r.bucket DESC LIMIT ?",
                # Each hour has a row per source at most: this many rows hold the last hours.
                (person_id, metric, start, end, last * ids if last else -1),
            ).fetchall()
            best: dict[int, tuple[Any, dict[str, Any]]] = {}
            for r in rows:
                key = rank(r["source"])
                if r["hour"] not in best or key < best[r["hour"]][0]:
                    best[r["hour"]] = (key, dict(r))
        return [row for _, (_, row) in sorted(best.items())]

    def trends(self, person_id: str, now: datetime) -> list[dict[str, Any]]:
        """The metrics whose last measurements all left the range of the ones before
        (trends.change), with the direction: a reading each for spot metrics, a day each for
        daily and dense ones, as the priority counts them."""
        fresh = to_ms(now) - trends.FRESH_DAYS * 86_400_000
        need = trends.RECENT + trends.BASE
        found = []
        for metric, points in self._trend_points(person_id, need, fresh, to_ms(now)).items():
            points.sort()
            if not points or points[-1][0] < fresh:
                continue
            if direction := trends.change([v for _, v in points]):
                found.append({"metric": metric, "direction": direction})
        return found

    def _trend_points(
        self, person_id: str, need: int, fresh: int, until: int
    ) -> dict[str, list[tuple[int, float]]]:
        """[(ms, value)] of each metric of a person, enough of the latest before until for a trend;
        a day each for daily and dense metrics, whole days only: the current one is not over."""
        today = to_ms(datetime.combine(self._day(until), datetime.min.time(), self._tz))
        since = fresh - 60 * 86_400_000
        # Spot readings of a dense metric, such as a sensor's HRV after an imported series.
        beside: dict[str, list[tuple[int, float]]] = {}
        with self._lock:
            spot = {
                r[0]
                for r in self._db.execute(
                    "SELECT DISTINCT metric FROM measurements WHERE person_id = ?", (person_id,)
                )
            }
            dense = {
                r[0] for r in self._db.execute("SELECT metric FROM series WHERE person_id = ?", (person_id,))
            }
            found: dict[str, list[tuple[int, float]]] = {}
            for metric in (spot | dense) & METRICS.keys():
                if metric in DAILY:
                    # Enough rows for the days needed, several origins a day included.
                    rows = [
                        dict(r)
                        for r in self._db.execute(
                            "SELECT person_id, metric, value, measured_at, source, extra FROM measurements"
                            " WHERE person_id = ? AND metric = ? AND measured_at <= ?"
                            " ORDER BY measured_at DESC LIMIT ?",
                            (person_id, metric, until, need * 8),
                        )
                    ]
                    starts = [r["measured_at"] for r in rows] + [
                        t[0]
                        for t in self._db.execute(
                            "SELECT start FROM day_totals WHERE person_id = ? AND metric = ? AND start <= ?"
                            " ORDER BY start DESC LIMIT ?",
                            (person_id, metric, until, need),
                        )
                    ]
                    days = self._with_totals(
                        self._counted_only(rows), person_id, [metric], min(starts, default=fresh), until + 1
                    )
                    found[metric] = [(r["measured_at"], r["value"]) for r in days if r["measured_at"] < today]
                elif metric not in dense:
                    found[metric] = [
                        (r[0], r[1])
                        for r in self._db.execute(
                            "SELECT measured_at, value FROM measurements WHERE person_id = ? AND metric = ?"
                            " AND measured_at <= ? ORDER BY measured_at DESC LIMIT ?",
                            (person_id, metric, until, need),
                        )
                    ]
                else:
                    beside[metric] = self._db.execute(
                        "SELECT measured_at, value FROM measurements WHERE person_id = ? AND metric = ?"
                        " AND measured_at >= ? AND measured_at <= ?",
                        (person_id, metric, since, until),
                    ).fetchall()
        # Dense series: a mean per local day, each hour from its best-ranked source; a day without
        # samples takes the mean of its spot readings.
        for metric in (dense - DAILY) & METRICS.keys():
            days: dict[Any, list[float]] = {}
            for hour in self._ranked_hours(person_id, metric, since, until + 1):
                day = days.setdefault(self._day(hour["hour"]), [0.0, 0])
                day[0] += hour["mean"] * hour["count"]
                day[1] += hour["count"]
            spots: dict[Any, list[float]] = {}
            for at, value in beside.get(metric, []):
                spots.setdefault(self._day(at), []).append(value)
            for day, values in spots.items():
                days.setdefault(day, [sum(values), len(values)])
            found[metric] = [
                (to_ms(datetime.combine(day, datetime.min.time(), self._tz)), total / count)
                for day, (total, count) in days.items()
                if day < self._day(today)
            ]
        return found

    def hour_summary(self, person_id: str, metric: str, hour: datetime) -> dict[str, float] | None:
        """Count, mean, min and max of the measurements in the hour starting at `hour`."""
        start = to_ms(hour)
        with self._lock:
            row = self._db.execute(
                "SELECT count(*) AS count, avg(value) AS mean, min(value) AS min, max(value) AS max"
                " FROM measurements WHERE person_id = ? AND metric = ?"
                " AND measured_at >= ? AND measured_at < ?",
                (person_id, metric, start, start + series.HOUR_MS),
            ).fetchone()
        return dict(row) if row["count"] else None

    def reattribute(self, measurement_id: str, person_id: str | None) -> Measurement:
        with self._lock, self._transaction():
            before = self._db.execute(
                "SELECT person_id FROM measurements WHERE id = ?", (measurement_id,)
            ).fetchone()
            if before is None:
                raise KeyError(measurement_id)
            self._db.execute(
                "UPDATE measurements SET person_id = ? WHERE id = ?", (person_id, measurement_id)
            )
            self._log("reattribute", measurement_id, before[0], person_id)
            row = self._db.execute("SELECT * FROM measurements WHERE id = ?", (measurement_id,)).fetchone()
        return _measurement(row)

    def origins(self, person_id: str, metrics: list[str]) -> list[dict[str, Any]]:
        """Where one person's readings of some metrics came from: count and time span per origin."""
        marks = ",".join("?" * len(metrics))
        with self._lock:
            rows = self._db.execute(
                "SELECT source, json_extract(extra, '$.app') AS app, count(*) AS count,"
                " min(measured_at) AS first, max(measured_at) AS last FROM measurements"
                f" WHERE person_id = ? AND metric IN ({marks}) GROUP BY source, app",
                (person_id, *metrics),
            ).fetchall()
            dense = self._db.execute(
                "SELECT s.source, sum(r.count) AS count, min(r.bucket) AS first, max(r.bucket) AS last"
                " FROM series s JOIN rollups_hour r ON r.series_id = s.id"
                f" WHERE s.person_id = ? AND s.metric IN ({marks}) GROUP BY s.id",
                (person_id, *metrics),
            ).fetchall()
        found = [
            {
                "origin": f"{r['source']}/{r['app']}" if r["app"] else r["source"],
                **{k: r[k] for k in ("count", "first", "last")},
            }
            for r in rows
        ]
        found += [
            {"origin": r["source"], "count": r["count"], "first": r["first"], "last": r["last"]}
            for r in dense
        ]
        return sorted(found, key=lambda r: -r["count"])

    def readings(
        self, person_id: str, metrics: list[str], before_ms: int | None, limit: int
    ) -> list[dict[str, Any]]:
        """One person's readings of some metrics, newest first, older than before_ms."""
        marks = ",".join("?" * len(metrics))
        with self._lock:
            rows = self._db.execute(
                "SELECT id, metric, value, measured_at, received_at, source, device_id, extra"
                f" FROM measurements WHERE person_id = ? AND metric IN ({marks}) AND measured_at < ?"
                " ORDER BY measured_at DESC LIMIT ?",
                (person_id, *metrics, before_ms if before_ms is not None else 2**62, limit),
            ).fetchall()
        return [
            {
                **dict(r),
                "extra": json.loads(r["extra"]) if r["extra"] else {},
                "origin": duplicates.origin(r["source"], r["extra"]),
            }
            for r in rows
        ]

    def hours(self, person_id: str, metric: str, before_ms: int | None, limit: int) -> list[dict[str, Any]]:
        """Hourly summaries of one person's dense series of a metric, newest first, each hour from
        its best-ranked source."""
        hours = self._ranked_hours(person_id, metric, 0, before_ms if before_ms is not None else 2**62, limit)
        return [
            {**{k: h[k] for k in ("hour", "count", "mean", "min", "max")}, "sources": [h["source"]]}
            for h in reversed(hours[-limit:])
        ]

    def delete_hour(self, person_id: str, metric: str, hour_ms: int) -> int:
        """Delete one hour of a person's dense series of a metric; its samples go to the change log."""
        deleted = 0
        with self._lock, self._transaction():
            for row in self._db.execute(
                "SELECT id, scale, source FROM series WHERE person_id = ? AND metric = ?", (person_id, metric)
            ).fetchall():
                block = self._db.execute(
                    "SELECT data FROM blocks WHERE series_id = ? AND hour = ?", (row["id"], hour_ms)
                ).fetchone()
                if block is None:
                    continue
                samples = series.decode(block[0])
                deleted += len(samples)
                self._db.execute("DELETE FROM blocks WHERE series_id = ? AND hour = ?", (row["id"], hour_ms))
                self._db.execute(
                    "DELETE FROM rollups_hour WHERE series_id = ? AND bucket = ?", (row["id"], hour_ms)
                )
                self._db.execute(
                    "DELETE FROM rollups_minute WHERE series_id = ? AND bucket >= ? AND bucket < ?",
                    (row["id"], hour_ms, hour_ms + series.HOUR_MS),
                )
                self._log(
                    "delete_hour",
                    f"{row['id']}@{hour_ms}",
                    {"source": row["source"], "samples": [[ms, raw / row["scale"]] for ms, raw in samples]},
                    None,
                )
        if metric in COUNTERS and deleted:
            self.refresh_totals(person_id, metric, [self._day(hour_ms)])
        return deleted

    def _day(self, ms: int):
        return from_ms(ms).astimezone(self._tz).date()

    def _rows(self, person_id: str, metric: str, start: int = 0, end: int = 2**62) -> list[dict[str, Any]]:
        return [
            dict(r)
            for r in self._db.execute(
                "SELECT id, value, measured_at, received_at, source, extra FROM measurements"
                " WHERE person_id = ? AND metric = ? AND measured_at BETWEEN ? AND ? ORDER BY measured_at",
                (person_id, metric, start, end),
            )
        ]

    def _drop(self, measurement_id: str, operation: str) -> None:
        row = self._db.execute("SELECT * FROM measurements WHERE id = ?", (measurement_id,)).fetchone()
        self._db.execute("DELETE FROM measurements WHERE id = ?", (measurement_id,))
        self._log(operation, measurement_id, dict(row), None)

    def _copy_of(self, m: Measurement) -> str | None:
        """The id of a stored reading this one copies: the same spot reading (within 5 minutes,
        same value) stored from another origin. Daily values compete rather than copy."""
        if m.metric in DAILY or m.person_id is None:
            return None
        at, mine = to_ms(m.measured_at), duplicates.origin(m.source, m.extra)
        window = duplicates.WINDOW_MS
        for r in self._rows(m.person_id, m.metric, at - window, at + window):
            twin = duplicates.same_value(m.metric, m.value, r["value"])
            if twin and r["id"] != m.id and duplicates.origin(r["source"], r["extra"]) != mine:
                return r["id"]
        return None

    def drop_copies(self) -> int:
        """Drop the spot readings stored twice through two origins, keeping the first stored."""
        dropped = 0
        with self._lock, self._transaction():
            keys = self._db.execute(
                "SELECT DISTINCT person_id, metric FROM measurements WHERE person_id IS NOT NULL"
            ).fetchall()
            for person_id, metric in keys:
                if metric in DAILY:
                    continue
                rows = self._rows(person_id, metric)
                gone: set[str] = set()
                for i, x in enumerate(rows):
                    if x["id"] in gone:
                        continue
                    for y in rows[i + 1 :]:
                        if y["measured_at"] - x["measured_at"] > duplicates.WINDOW_MS:
                            break
                        if (
                            y["id"] not in gone
                            and duplicates.origin(y["source"], y["extra"])
                            != duplicates.origin(x["source"], x["extra"])
                            and duplicates.same_value(metric, x["value"], y["value"])
                        ):
                            later = max(x, y, key=lambda r: (r["received_at"], r["id"]))
                            gone.add(later["id"])
                            self._drop(later["id"], "drop_copy")
                            dropped += 1
                            if later is x:
                                break
        return dropped

    def put_sleep(
        self, person_id: str, night: str, origin: str, segments: list[tuple[int, int, str]]
    ) -> None:
        """Replace one app's stages of a night; night is the local date one wakes up."""
        with self._lock, self._transaction():
            self._db.execute(
                "DELETE FROM sleep_stages WHERE person_id = ? AND night = ? AND origin = ?",
                (person_id, night, origin),
            )
            self._db.executemany(
                "INSERT INTO sleep_stages VALUES (?, ?, ?, ?, ?, ?)",
                # Some apps write stages that last no time.
                [(person_id, night, origin, *segment) for segment in segments if segment[1] > segment[0]],
            )

    def sleep(self, person_id: str, since: str) -> list[dict[str, Any]]:
        """Nights from a local date on, newest first, each with its stages: of the sources that
        know stages, the best-ranked, then the one that slept longest. In-bed time is stored,
        not shown."""
        with self._lock:
            rank = self._ranker(person_id, "sleep_session")
            rows = self._db.execute(
                "SELECT night, origin, start, end, stage FROM sleep_stages"
                " WHERE person_id = ? AND night >= ? AND stage != 'inbed' ORDER BY night DESC, start",
                (person_id, since),
            ).fetchall()
        apps: dict[tuple[str, str], list[list[Any]]] = {}
        for r in rows:
            apps.setdefault((r["night"], r["origin"]), []).append([r["start"], r["end"], r["stage"]])
        nights: dict[str, tuple[Any, dict[str, Any]]] = {}
        for (night, origin), segments in apps.items():
            if not any(stage in ("core", "deep", "rem") for *_, stage in segments):
                continue
            asleep = sum(end - start for start, end, stage in segments if stage != "awake")
            key = (*rank(origin)[:2], -asleep)
            if night not in nights or key < nights[night][0]:
                nights[night] = (key, {"night": night, "origin": origin, "segments": segments})
        return [nights[night][1] for night in sorted(nights, reverse=True)]

    def day(self, person_id: str, start: datetime, end: datetime) -> list[dict[str, Any]]:
        """One person's readings between start and end, every metric, oldest first."""
        with self._lock:
            rows = self._db.execute(
                "SELECT person_id, metric, value, measured_at, source, extra FROM measurements"
                " WHERE person_id = ? AND measured_at >= ? AND measured_at < ? ORDER BY measured_at",
                (person_id, to_ms(start), to_ms(end)),
            ).fetchall()
            rows = self._with_totals(
                self._counted_only([dict(r) for r in rows]), person_id, COUNTERS, to_ms(start), to_ms(end)
            )
        return [
            {
                "metric": r["metric"],
                "value": r["value"],
                "measured_at": r["measured_at"],
                # A total counted from several sources has no single origin.
                "origin": duplicates.origin(r["source"], r["extra"]) if "source" in r else "counted",
            }
            for r in rows
        ]

    def means(self, person_id: str, metrics: list[str], start: datetime, end: datetime) -> dict[str, float]:
        """Mean of each metric's readings between start and end; metrics without any are left out."""
        marks = ",".join("?" * len(metrics))
        with self._lock:
            rows = self._db.execute(
                "SELECT person_id, metric, value, measured_at, source, extra FROM measurements"
                f" WHERE person_id = ? AND metric IN ({marks}) AND measured_at >= ? AND measured_at < ?",
                (person_id, *metrics, to_ms(start), to_ms(end)),
            ).fetchall()
            rows = self._with_totals(
                self._counted_only([dict(r) for r in rows]), person_id, metrics, to_ms(start), to_ms(end)
            )
        values: dict[str, list[float]] = {}
        for r in rows:
            values.setdefault(r["metric"], []).append(r["value"])
        return {metric: sum(v) / len(v) for metric, v in values.items()}

    def recent(self, limit: int) -> list[dict[str, Any]]:
        """The household's latest readings, newest first."""
        with self._lock:
            rows = self._db.execute(
                "SELECT id, person_id, metric, value, measured_at, source, extra FROM measurements"
                " WHERE person_id IS NOT NULL ORDER BY measured_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            {
                **{k: r[k] for k in ("id", "person_id", "metric", "value", "measured_at")},
                "origin": duplicates.origin(r["source"], r["extra"]),
            }
            for r in rows
        ]

    def drop_daily_except(
        self, person_id: str, source: str, metric: str, keep: set[str], span: tuple[datetime, datetime]
    ) -> int:
        """Delete a source's daily rows of one metric within span that a fresh computation no longer has."""
        with self._lock, self._transaction():
            rows = self._db.execute(
                "SELECT * FROM measurements WHERE person_id = ? AND source = ? AND metric = ?"
                " AND measured_at BETWEEN ? AND ?",
                (person_id, source, metric, to_ms(span[0]), to_ms(span[1])),
            ).fetchall()
            stale = [row for row in rows if row["id"] not in keep]
            for row in stale:
                self._db.execute("DELETE FROM measurements WHERE id = ?", (row["id"],))
                self._log("drop_daily", row["id"], dict(row), None)
        return len(stale)

    def delete_measurement(self, measurement_id: str) -> Measurement:
        """Delete one measurement; the full row is kept in the change log."""
        with self._lock, self._transaction():
            row = self._db.execute("SELECT * FROM measurements WHERE id = ?", (measurement_id,)).fetchone()
            if row is None:
                raise KeyError(measurement_id)
            self._db.execute("DELETE FROM measurements WHERE id = ?", (measurement_id,))
            self._log("delete_measurement", measurement_id, dict(row), None)
        return _measurement(row)

    def delete_source(self, person_id: str, metric: str, origins: list[str]) -> dict[str, int]:
        """Delete what these origins recorded of one metric of a person, and for sleep their
        nights' stages and minutes per stage; day totals are counted again. Readings go to the
        change log in full, series as their hour count. Returns {"readings", "hours", "nights"}."""
        wanted = set(origins)
        metrics = [metric]
        if metric == "sleep_session":
            metrics += ["sleep_deep", "sleep_rem", "sleep_light", "sleep_awake"]
        with self._lock, self._transaction():
            readings = [
                dict(r)
                for r in self._db.execute(
                    "SELECT * FROM measurements WHERE person_id = ?"
                    f" AND metric IN ({','.join('?' * len(metrics))})",
                    (person_id, *metrics),
                )
                if duplicates.origin(r["source"], r["extra"]) in wanted
            ]
            self._db.executemany("DELETE FROM measurements WHERE id = ?", [(r["id"],) for r in readings])
            hours = 0
            for series_id, origin in self._db.execute(
                f"SELECT id, source FROM series WHERE person_id = ? AND metric = ?"
                f" AND source IN ({','.join('?' * len(wanted))})",
                (person_id, metric, *wanted),
            ).fetchall():
                count = self._db.execute(
                    "SELECT count(*) FROM blocks WHERE series_id = ?", (series_id,)
                ).fetchone()[0]
                hours += count
                for table in ("blocks", "rollups_hour", "rollups_minute"):
                    self._db.execute(f"DELETE FROM {table} WHERE series_id = ?", (series_id,))
                self._db.execute("DELETE FROM series WHERE id = ?", (series_id,))
                self._log("delete_series", f"{person_id}/{metric}/{origin}", {"hours": count}, None)
            nights = 0
            if metric == "sleep_session":
                marks = ",".join("?" * len(wanted))
                nights = self._db.execute(
                    "SELECT count(DISTINCT night) FROM sleep_stages"
                    f" WHERE person_id = ? AND origin IN ({marks})",
                    (person_id, *wanted),
                ).fetchone()[0]
                self._db.execute(
                    f"DELETE FROM sleep_stages WHERE person_id = ? AND origin IN ({marks})",
                    (person_id, *wanted),
                )
            if readings:
                self._log(
                    "delete_source",
                    f"{person_id}/{metric}",
                    {"origins": sorted(wanted), "rows": readings},
                    None,
                )
        if metric in COUNTERS:
            self.refresh_totals(person_id, metric)
        return {"readings": len(readings), "hours": hours, "nights": nights}

    # Dense series

    def series_id(self, person_id: str | None, metric: str, source: str, running_total: bool = False) -> int:
        """A series' id, created if new; running_total for a counter whose samples are the day's
        total so far, as HA states are, rather than amounts over intervals."""
        definition = METRICS[metric]
        with self._lock, self._transaction():
            # Looked up first: UNIQUE does not catch a repeated NULL person.
            row = self._db.execute(
                "SELECT id FROM series WHERE person_id IS ? AND metric = ? AND source = ?",
                (person_id, metric, source),
            ).fetchone()
            if row:
                return row[0]
            return self._db.execute(
                "INSERT INTO series (person_id, metric, source, unit, scale, running_total)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (person_id, metric, source, definition.unit, sample_scale(metric), running_total),
            ).lastrowid

    def drop_legacy(
        self, person_id: str, prefix: str, writers: Iterable[str], start: datetime, end: datetime
    ) -> None:
        """Remove what an import made before it named devices, for the writers and the span
        (first and last record) a new import has just covered again."""
        hours = (to_ms(start) - to_ms(start) % series.HOUR_MS, to_ms(end) + 1)
        # A night is named after the day one wakes up, half a day after it starts at most.
        nights = (start.date().isoformat(), (end + timedelta(days=1)).date().isoformat())
        with self._lock, self._transaction():
            for writer in writers:
                origin = f"{prefix}_legacy/{writer}"
                ids = [
                    r[0]
                    for r in self._db.execute(
                        "SELECT id FROM series WHERE person_id = ? AND source = ?", (person_id, origin)
                    )
                ]
                for series_id in ids:
                    for table, column in (
                        ("blocks", "hour"),
                        ("rollups_minute", "bucket"),
                        ("rollups_hour", "bucket"),
                    ):
                        self._db.execute(
                            f"DELETE FROM {table} WHERE series_id = ? AND {column} >= ? AND {column} < ?",
                            (series_id, *hours),
                        )
                    if not self._db.execute(
                        "SELECT 1 FROM blocks WHERE series_id = ?", (series_id,)
                    ).fetchone():
                        self._db.execute("DELETE FROM series WHERE id = ?", (series_id,))
                self._db.execute(
                    "DELETE FROM sleep_stages"
                    " WHERE person_id = ? AND origin = ? AND night >= ? AND night < ?",
                    (person_id, origin, *nights),
                )

    def drop_series(self, person_id: str, metric: str, source: str) -> None:
        """Delete one series with its samples, when a fresh import has replaced it."""
        with self._lock, self._transaction():
            row = self._db.execute(
                "SELECT id FROM series WHERE person_id = ? AND metric = ? AND source = ?",
                (person_id, metric, source),
            ).fetchone()
            if row is None:
                return
            for table in ("blocks", "rollups_minute", "rollups_hour"):
                self._db.execute(f"DELETE FROM {table} WHERE series_id = ?", (row[0],))
            self._db.execute("DELETE FROM series WHERE id = ?", (row[0],))
            self._log("drop_series", f"{person_id}/{metric}/{source}", None, None)

    def add_samples(
        self, series_id: int, samples: Iterable[tuple[datetime, float] | tuple[datetime, float, int]]
    ) -> list[datetime]:
        """Merge samples, (time, value) or (time, value, duration in ms), into their hourly blocks
        and rollups; return the hours touched. Where a series of the same family (the same device
        through another path) holds the same hour, the hour with fewer samples is dropped."""
        with self._lock:
            scale, person_id, metric, origin = self._db.execute(
                "SELECT scale, person_id, metric, source FROM series WHERE id = ?", (series_id,)
            ).fetchone()
            family = self._source(origin)[0]
            twins = [
                r[0]
                for r in self._db.execute(
                    "SELECT id, source FROM series WHERE person_id IS ? AND metric = ? AND id != ?",
                    (person_id, metric, series_id),
                )
                if self._source(r[1])[0] == family
            ]
            marks = ",".join("?" * len(twins))
            twins_sql = f"SELECT series_id, data FROM blocks WHERE hour = ? AND series_id IN ({marks})"
            copies = 0
            by_hour: dict[int, list[series.Span]] = {}
            # Before a compression's date only hourly totals are kept: a reimport adds nothing there.
            compressed = self._compressed_before()
            for moment, value, *duration in samples:
                ms = to_ms(moment)
                if ms < compressed:
                    continue
                raw = series.to_raw(value, scale)
                by_hour.setdefault(ms - ms % series.HOUR_MS, []).append(
                    (ms, raw, duration[0] if duration else 0)
                )
            with self._transaction():
                for hour, new in by_hour.items():
                    row = self._db.execute(
                        "SELECT data FROM blocks WHERE series_id = ? AND hour = ?", (series_id, hour)
                    ).fetchone()
                    merged = series.merge(series.decode_spans(row[0]) if row else [], new)
                    fuller = False
                    for twin, data in self._db.execute(twins_sql, (hour, *twins)).fetchall() if twins else []:
                        copies += 1
                        if len(series.decode(data)) >= len(merged):
                            fuller = True
                        else:
                            self._drop_hour(twin, hour)
                    if fuller:
                        if row:
                            self._drop_hour(series_id, hour)
                        continue
                    self._db.execute(
                        "INSERT OR REPLACE INTO blocks VALUES (?, ?, ?)",
                        (series_id, hour, series.encode(merged)),
                    )
                    tables = [("rollups_hour", series.HOUR_MS)]
                    if len(merged) > series.DENSE_HOUR:
                        tables.append(("rollups_minute", series.MINUTE_MS))
                    for table, bucket in tables:
                        self._db.executemany(
                            f"INSERT OR REPLACE INTO {table} VALUES (?, ?, ?, ?, ?, ?)",
                            [(series_id, *r) for r in series.rollups(merged, bucket, scale)],
                        )
                if copies:
                    self._log("drop_copy_hours", f"{person_id}/{metric}/{origin}", None, copies)
        return [from_ms(hour) for hour in sorted(by_hour)]

    def _drop_hour(self, series_id: int, hour: int) -> None:
        self._db.execute("DELETE FROM blocks WHERE series_id = ? AND hour = ?", (series_id, hour))
        self._db.execute("DELETE FROM rollups_hour WHERE series_id = ? AND bucket = ?", (series_id, hour))
        self._db.execute(
            "DELETE FROM rollups_minute WHERE series_id = ? AND bucket >= ? AND bucket < ?",
            (series_id, hour, hour + series.HOUR_MS),
        )

    def samples(self, series_id: int, start: datetime, end: datetime) -> list[tuple[datetime, float]]:
        start_ms, end_ms = to_ms(start), to_ms(end)
        with self._lock:
            scale = self._db.execute("SELECT scale FROM series WHERE id = ?", (series_id,)).fetchone()[0]
            rows = self._db.execute(
                "SELECT data FROM blocks WHERE series_id = ? AND hour > ? AND hour < ? ORDER BY hour",
                (series_id, start_ms - series.HOUR_MS, end_ms),
            ).fetchall()
        return [
            (from_ms(ms), raw / scale)
            for row in rows
            for ms, raw in series.decode(row[0])
            if start_ms <= ms < end_ms
        ]

    def rollups(
        self, series_id: int, resolution: str, start: datetime, end: datetime
    ) -> list[dict[str, Any]]:
        table = {"minute": "rollups_minute", "hour": "rollups_hour"}[resolution]
        with self._lock:
            rows = self._db.execute(
                f"SELECT bucket, count, mean, min, max FROM {table}"
                " WHERE series_id = ? AND bucket >= ? AND bucket < ? ORDER BY bucket",
                (series_id, to_ms(start), to_ms(end)),
            ).fetchall()
        return [{**dict(row), "bucket": from_ms(row["bucket"])} for row in rows]


def _measurement(row: sqlite3.Row) -> Measurement:
    return Measurement(
        id=row["id"],
        person_id=row["person_id"],
        metric=row["metric"],
        value=row["value"],
        measured_at=from_ms(row["measured_at"]),
        received_at=from_ms(row["received_at"]),
        source=row["source"],
        device_id=row["device_id"],
        session_id=row["session_id"],
        extra=json.loads(row["extra"]) if row["extra"] else {},
    )
