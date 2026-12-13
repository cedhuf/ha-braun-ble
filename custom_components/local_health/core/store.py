"""SQLite store: persons, discrete measurements, dense series and the change log.

Synchronous and thread-safe; Home Assistant code calls it from the executor.
Times are stored as integer milliseconds since the epoch, UTC.
"""

from __future__ import annotations

from collections.abc import Iterable
import csv
import io
from datetime import UTC, date, datetime, timedelta, tzinfo
import json
from pathlib import Path
import sqlite3
import threading
import time
from typing import Any
import uuid
import zipfile

from . import duplicates, priority, series, sources
from .model import COUNTERS, METRICS, Measurement, sample_scale

_MIGRATIONS = [
    """
    CREATE TABLE persons (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        ha_person TEXT UNIQUE
    );
    CREATE TABLE measurements (
        id TEXT PRIMARY KEY,
        person_id TEXT REFERENCES persons(id),
        metric TEXT NOT NULL,
        value REAL NOT NULL,
        unit TEXT NOT NULL,
        measured_at INTEGER NOT NULL,
        received_at INTEGER NOT NULL,
        source TEXT NOT NULL,
        device_id TEXT,
        session_id TEXT,
        extra TEXT
    );
    CREATE INDEX measurements_by_person ON measurements(person_id, metric, measured_at);
    CREATE TABLE series (
        id INTEGER PRIMARY KEY,
        person_id TEXT REFERENCES persons(id),
        metric TEXT NOT NULL,
        source TEXT NOT NULL,
        unit TEXT NOT NULL,
        scale INTEGER NOT NULL,
        UNIQUE (person_id, metric, source)
    );
    CREATE TABLE blocks (
        series_id INTEGER NOT NULL REFERENCES series(id),
        hour INTEGER NOT NULL,
        data BLOB NOT NULL,
        PRIMARY KEY (series_id, hour)
    ) WITHOUT ROWID;
    CREATE TABLE rollups_minute (
        series_id INTEGER NOT NULL, bucket INTEGER NOT NULL,
        count INTEGER NOT NULL, mean REAL NOT NULL, min REAL NOT NULL, max REAL NOT NULL,
        PRIMARY KEY (series_id, bucket)
    ) WITHOUT ROWID;
    CREATE TABLE rollups_hour (
        series_id INTEGER NOT NULL, bucket INTEGER NOT NULL,
        count INTEGER NOT NULL, mean REAL NOT NULL, min REAL NOT NULL, max REAL NOT NULL,
        PRIMARY KEY (series_id, bucket)
    ) WITHOUT ROWID;
    CREATE TABLE changes (
        id INTEGER PRIMARY KEY,
        at INTEGER NOT NULL,
        operation TEXT NOT NULL,
        target TEXT NOT NULL,
        before TEXT,
        after TEXT
    );
    """,
    """
    CREATE TABLE links (
        entity_id TEXT PRIMARY KEY,
        config_entry_id TEXT NOT NULL,
        platform TEXT NOT NULL,
        metric TEXT NOT NULL,
        person_id TEXT NOT NULL REFERENCES persons(id),
        daily INTEGER NOT NULL,
        linked_at INTEGER NOT NULL
    );
    CREATE TABLE seen_entries (config_entry_id TEXT PRIMARY KEY);
    """,
    """
    CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
    INSERT INTO settings SELECT 'onboarded', '1' WHERE EXISTS (SELECT 1 FROM links);
    """,
    f"""
    DELETE FROM rollups_minute WHERE EXISTS (
        SELECT 1 FROM rollups_hour h WHERE h.series_id = rollups_minute.series_id
        AND h.bucket = rollups_minute.bucket - rollups_minute.bucket % {series.HOUR_MS}
        AND h.count <= {series.DENSE_HOUR}
    );
    CREATE TABLE rules (
        person_id TEXT NOT NULL,
        metric TEXT NOT NULL,
        origin_a TEXT NOT NULL,
        origin_b TEXT NOT NULL,
        preferred TEXT,
        created_at INTEGER NOT NULL,
        PRIMARY KEY (person_id, metric, origin_a, origin_b)
    );
    """,
    """
    CREATE TABLE sleep_stages (
        person_id TEXT NOT NULL,
        night TEXT NOT NULL,
        origin TEXT NOT NULL,
        start INTEGER NOT NULL,
        end INTEGER NOT NULL,
        stage TEXT NOT NULL
    );
    CREATE INDEX sleep_stages_night ON sleep_stages (person_id, night);
    """,
    # Apple imports now name the device behind each app: what came before cannot be split, so it
    # is set apart until the next import replaces it.
    """
    CREATE TABLE sources (
        origin TEXT PRIMARY KEY,
        family TEXT NOT NULL,
        kind TEXT NOT NULL,
        by_user INTEGER NOT NULL DEFAULT 0
    );
    UPDATE series SET source = 'apple_health_legacy/' || substr(source, 14)
        WHERE source LIKE 'apple_health/%';
    UPDATE sleep_stages SET origin = 'apple_health_legacy/' || substr(origin, 14)
        WHERE origin LIKE 'apple_health/%';
    """,
    # Copies are now found at write; the rules users set per pair of origins are gone.
    """
    DROP TABLE rules;
    """,
    # A day counter's total as the priority counts it, rebuilt from the samples.
    """
    CREATE TABLE day_totals (
        person_id TEXT NOT NULL,
        metric TEXT NOT NULL,
        day TEXT NOT NULL,
        start INTEGER NOT NULL,
        value REAL NOT NULL,
        origins TEXT NOT NULL,
        PRIMARY KEY (person_id, metric, day)
    ) WITHOUT ROWID;
    """,
]


# Day counter series hold the detail behind a daily row, not readings of their own.
_NOT_COUNTER = "s.metric NOT IN (" + ",".join(f"'{m}'" for m in COUNTERS) + ")"


def to_ms(moment: datetime) -> int:
    return round(moment.timestamp() * 1000)


def from_ms(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, UTC)


class Store:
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
        for number, script in enumerate(_MIGRATIONS[version:], start=version + 1):
            with self._transaction():
                for statement in script.split(";"):
                    if statement.strip():
                        self._db.execute(statement)
                self._db.execute(f"PRAGMA user_version={number}")
        if 0 < version < 4 <= len(_MIGRATIONS):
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
                    (p, m, at - 36 * series.HOUR_MS if m in duplicates.DAILY else at),
                )
            ]
            rows = self._counted_only(rows)
            rows += [r for r in self._totals(None, COUNTERS, 0, 2**62) if r["person_id"] is not None]
            dense = self._db.execute(
                "SELECT s.person_id, s.metric, s.unit, s.scale, b.data, max(b.hour)"
                " FROM series s JOIN blocks b ON b.series_id = s.id"
                f" WHERE s.person_id IS NOT NULL AND {_NOT_COUNTER} GROUP BY s.id"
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

    def copy_to(self, path: Path | str) -> None:
        """A consistent copy of the whole database, taken while it stays in use."""
        target = sqlite3.connect(path)
        try:
            with self._lock:
                self._db.backup(target)
        finally:
            target.close()

    def export_csv(self, path: Path | str, person_id: str | None = None) -> None:
        """A zip of plain CSV files: persons, measurements and dense samples, times in ISO 8601 UTC."""
        where, args = ("WHERE person_id = ?", (person_id,)) if person_id else ("", ())
        with self._lock:
            persons = self._db.execute(
                f"SELECT id, name, ha_person FROM persons {where.replace('person_id', 'id')}", args
            ).fetchall()
            measurements = self._db.execute(
                "SELECT person_id, metric, value, measured_at, source, device_id, session_id, extra"
                f" FROM measurements {where} ORDER BY person_id, metric, measured_at",
                args,
            ).fetchall()
            series_rows = self._db.execute(
                f"SELECT id, person_id, metric, source, unit, scale FROM series {where}", args
            ).fetchall()

        def iso(ms: int) -> str:
            return from_ms(ms).isoformat().replace("+00:00", "Z")

        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:

            def table(name: str, header: list[str], rows: Iterable[Iterable[Any]]) -> None:
                with archive.open(name, "w") as raw, io.TextIOWrapper(raw, "utf-8", newline="") as text:
                    writer = csv.writer(text)
                    writer.writerow(header)
                    writer.writerows(rows)

            table("persons.csv", ["person_id", "name", "ha_person"], persons)
            header = ["person_id", "metric", "value", "unit", "measured_at", "source", "device_id"]
            table(
                "measurements.csv",
                [*header, "session", "extra"],
                (
                    (
                        *(r["person_id"], r["metric"], r["value"], METRICS[r["metric"]].unit),
                        *(iso(r["measured_at"]), r["source"], r["device_id"], r["session_id"], r["extra"]),
                    )
                    for r in measurements
                ),
            )

            def samples() -> Iterable[tuple[Any, ...]]:
                for s in series_rows:
                    with self._lock:
                        blocks = self._db.execute(
                            "SELECT data FROM blocks WHERE series_id = ? ORDER BY hour", (s["id"],)
                        ).fetchall()
                    for block in blocks:
                        for ms, raw, duration in series.decode_spans(block[0]):
                            value = raw if s["scale"] == 1 else raw / s["scale"]
                            seconds = duration / 1000 if duration else ""
                            yield (
                                s["person_id"],
                                s["metric"],
                                value,
                                s["unit"],
                                iso(ms),
                                seconds,
                                s["source"],
                            )

            table(
                "samples.csv",
                ["person_id", "metric", "value", "unit", "time", "duration_s", "source"],
                samples(),
            )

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
        if m.metric in duplicates.DAILY or m.person_id is None:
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
                if metric in duplicates.DAILY:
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
                [(person_id, night, origin, *segment) for segment in segments],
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

    # Dense series

    def series_id(self, person_id: str | None, metric: str, source: str) -> int:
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
                "INSERT INTO series (person_id, metric, source, unit, scale) VALUES (?, ?, ?, ?, ?)",
                (person_id, metric, source, definition.unit, sample_scale(metric)),
            ).lastrowid

    def put_sources(self, found: dict[str, tuple[str, str]]) -> None:
        """Record the family and kind of origins, keeping what the user set."""
        with self._lock, self._transaction():
            self._db.executemany(
                "INSERT INTO sources (origin, family, kind) VALUES (?, ?, ?)"
                " ON CONFLICT (origin) DO UPDATE SET family = excluded.family, kind = excluded.kind"
                " WHERE by_user = 0",
                [(origin, family, kind) for origin, (family, kind) in found.items()],
            )

    def set_source(self, origin: str, family: str, kind: str) -> None:
        """The user's family and kind for an origin, which later imports keep."""
        if kind not in sources.KINDS:
            raise ValueError(f"unknown kind {kind}")
        with self._lock, self._transaction():
            self._db.execute("INSERT OR REPLACE INTO sources VALUES (?, ?, ?, 1)", (origin, family, kind))
        for person in self.persons():
            for metric in COUNTERS:
                self.refresh_totals(person["id"], metric)

    def source(self, origin: str) -> tuple[str, str]:
        """(family, kind) of an origin: as recorded, else the default."""
        with self._lock:
            return self._source(origin)

    def _source(self, origin: str) -> tuple[str, str]:
        row = self._db.execute("SELECT family, kind FROM sources WHERE origin = ?", (origin,)).fetchone()
        return (row["family"], row["kind"]) if row else sources.default(origin)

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

    def order(self, person_id: str) -> dict[str, list[str]]:
        """A person's order of families: {"*": [...], metric: [...]}, best first."""
        value = self.setting(f"order:{person_id}")
        return json.loads(value) if value else {}

    def set_order(self, person_id: str, order: dict[str, list[str]]) -> None:
        """Change which sources count for a person, and recount the day counters' history."""
        self.set_setting(f"order:{person_id}", json.dumps(order))
        for metric in COUNTERS:
            self.refresh_totals(person_id, metric)

    def conflicts(self, person_id: str) -> list[dict[str, Any]]:
        """Per metric, the families that measured it at the same time (the same hour for series,
        the same day for daily values, the same night for sleep), best-ranked first."""
        with self._lock:
            times: dict[str, dict[str, set[int | str]]] = {}
            for metric, origin, hour in self._db.execute(
                "SELECT s.metric, s.source, b.hour FROM series s JOIN blocks b ON b.series_id = s.id"
                " WHERE s.person_id = ?",
                (person_id,),
            ):
                times.setdefault(metric, {}).setdefault(origin, set()).add(hour)
            for metric, source, extra, at in self._db.execute(
                "SELECT metric, source, extra, measured_at FROM measurements WHERE person_id = ?",
                (person_id,),
            ):
                if metric in duplicates.DAILY and metric not in COUNTERS:
                    origin = duplicates.origin(source, extra)
                    times.setdefault(metric, {}).setdefault(origin, set()).add(self._day(at).isoformat())
            for night, origin in self._db.execute(
                "SELECT DISTINCT night, origin FROM sleep_stages WHERE person_id = ? AND stage != 'inbed'",
                (person_id,),
            ):
                # A night's stages rank with its sleep: one place to order both.
                times.setdefault("sleep_session", {}).setdefault(origin, set()).add(night)
            found = []
            for metric, origins in times.items():
                rank = self._ranker(person_id, metric)
                families: dict[str, dict[str, Any]] = {}
                for origin, seen in origins.items():
                    family, kind = self._source(origin)
                    f = families.setdefault(
                        family, {"family": family, "kind": kind, "origins": [], "times": set()}
                    )
                    f["origins"].append(origin)
                    f["times"] |= seen
                shared = {
                    t
                    for a in families.values()
                    for b in families.values()
                    if a is not b
                    for t in a["times"] & b["times"]
                }
                if not shared:
                    continue
                ranked = sorted(families.values(), key=lambda f: rank(f["origins"][0]))
                found.append(
                    {
                        "metric": metric,
                        "shared": len(shared),
                        "unit": "hour" if isinstance(next(iter(shared)), int) else "day",
                        "families": [
                            {
                                "family": f["family"],
                                "kind": f["kind"],
                                "origins": sorted(f["origins"]),
                                "count": len(f["times"]),
                                "shared": len(f["times"] & shared),
                            }
                            for f in ranked
                        ],
                    }
                )
        return sorted(found, key=lambda c: -c["shared"])

    def _ranker(self, person_id: str, metric: str):
        value = self._db.execute(
            "SELECT value FROM settings WHERE key = ?", (f"order:{person_id}",)
        ).fetchone()
        return priority.ranker(json.loads(value[0]) if value else {}, metric, self._source)

    def _counted_only(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Rows with, for daily values, only the best-ranked origin of each person, metric and
        local day. Rows need person_id, metric, measured_at, source and extra."""
        rankers: dict[tuple[str, str], Any] = {}
        best: dict[tuple[str, str, date], tuple[Any, dict[str, Any]]] = {}
        kept = []
        for r in rows:
            if r["metric"] not in duplicates.DAILY:
                kept.append(r)
                continue
            key = (r["person_id"], r["metric"])
            if key not in rankers:
                rankers[key] = self._ranker(*key)
            rank = rankers[key](duplicates.origin(r["source"], r["extra"]))
            day = (*key, self._day(r["measured_at"]))
            if day not in best or rank < best[day][0]:
                best[day] = (rank, r)
        return sorted([*kept, *(r for _, r in best.values())], key=lambda r: r["measured_at"])

    def _with_totals(
        self, rows: list[dict[str, Any]], person_id: str | None, metrics: Iterable[str], start: int, end: int
    ) -> list[dict[str, Any]]:
        """Rows where a day counted from samples replaces that day's daily rows; days without
        samples keep their daily row."""
        totals = self._totals(person_id, metrics, start, end)
        counted = {(t["person_id"], t["metric"], self._day(t["measured_at"])) for t in totals}
        rows = [r for r in rows if (r["person_id"], r["metric"], self._day(r["measured_at"])) not in counted]
        return sorted([*rows, *totals], key=lambda r: r["measured_at"])

    def _totals(
        self, person_id: str | None, metrics: Iterable[str], start: int, end: int
    ) -> list[dict[str, Any]]:
        """Day counter totals as rows, dated at the start of their local day."""
        marks = ",".join("?" * len(metrics := [m for m in metrics if m in COUNTERS]))
        if not metrics:
            return []
        rows = self._db.execute(
            "SELECT person_id, metric, start AS measured_at, value, origins FROM day_totals"
            f" WHERE (person_id = ? OR ? IS NULL) AND metric IN ({marks}) AND start >= ? AND start < ?",
            (person_id, person_id, *metrics, start, end),
        ).fetchall()
        return [{**dict(r), "unit": METRICS[r["metric"]].unit} for r in rows]

    def _counted(
        self, person_id: str, metric: str, start: int, end: int, bucket_ms: int
    ) -> tuple[dict[int, float], dict[str, float]]:
        """A day counter between start and end (ms), as the priority counts it: amounts per
        bucket, and how much each origin gave."""
        rank = self._ranker(person_id, metric)
        by_origin: dict[str, list[tuple[int, int, float]]] = {}
        for series_id, origin, scale in self._db.execute(
            "SELECT id, source, scale FROM series WHERE person_id = ? AND metric = ?", (person_id, metric)
        ).fetchall():
            samples = [
                (ms, raw / scale, duration)
                for (data,) in self._db.execute(
                    "SELECT data FROM blocks WHERE series_id = ? AND hour >= ? AND hour < ? ORDER BY hour",
                    (series_id, start - start % series.HOUR_MS, end),
                ).fetchall()
                for ms, raw, duration in series.decode_spans(data)
                if start <= ms < end
            ]
            if samples:
                by_origin[origin] = priority.spans(origin, samples, start)
        origins = sorted(by_origin, key=rank)
        buckets, totals = priority.count([by_origin[o] for o in origins], bucket_ms)
        return buckets, dict(zip(origins, totals))

    def counted_hours(self, person_id: str, metric: str, start: datetime, end: datetime) -> list[list[float]]:
        """A day counter hour by hour between start and end, [hour ms, amount], every source
        counted where better ones measured nothing."""
        assert metric in COUNTERS
        with self._lock:
            buckets, _ = self._counted(person_id, metric, to_ms(start), to_ms(end), series.HOUR_MS)
        return [[hour, amount] for hour, amount in sorted(buckets.items())]

    def refresh_totals(self, person_id: str, metric: str, days: Iterable[date] | None = None) -> None:
        """Recount the day totals of a counter, for some local days or all that have samples. Days
        before a compression keep the totals counted from their full detail."""
        with self._lock:
            kept = self._db.execute("SELECT value FROM settings WHERE key = 'compressed_before'").fetchone()
            frozen = int(kept[0]) if kept else 0
            if days is None:
                hours = self._db.execute(
                    "SELECT DISTINCT b.hour FROM blocks b JOIN series s ON s.id = b.series_id"
                    " WHERE s.person_id = ? AND s.metric = ?",
                    (person_id, metric),
                ).fetchall()
                days = {self._day(h) for (h,) in hours}
            for day in sorted(set(days)):
                start = datetime.combine(day, datetime.min.time(), self._tz)
                end = datetime.combine(day + timedelta(days=1), datetime.min.time(), self._tz)
                if to_ms(start) < frozen:
                    continue
                _, given = self._counted(person_id, metric, to_ms(start), to_ms(end), series.HOUR_MS)
                with self._transaction():
                    if given:
                        self._db.execute(
                            "INSERT OR REPLACE INTO day_totals VALUES (?, ?, ?, ?, ?, ?)",
                            (
                                person_id,
                                metric,
                                day.isoformat(),
                                to_ms(start),
                                sum(given.values()),
                                json.dumps(given),
                            ),
                        )
                    else:
                        self._db.execute(
                            "DELETE FROM day_totals WHERE person_id = ? AND metric = ? AND day = ?",
                            (person_id, metric, day.isoformat()),
                        )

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
            kept = self._db.execute("SELECT value FROM settings WHERE key = 'compressed_before'").fetchone()
            # Before a compression's date only hourly totals are kept: a reimport adds nothing there.
            compressed = int(kept[0]) if kept else 0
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

    # The store itself

    def usage(self) -> dict[str, Any]:
        """Size of the file and of what each person, measurement and source holds in it, and how
        much the last year added."""
        year_ago = to_ms(datetime.now(UTC) - timedelta(days=365))
        row_size = "80 + length(id) + length(coalesce(extra, ''))"
        with self._lock:
            pages, size, free = (
                self._db.execute(f"PRAGMA {p}").fetchone()[0]
                for p in ("page_count", "page_size", "freelist_count")
            )
            parts: dict[tuple[str | None, str, str], dict[str, int]] = {}
            for person, metric, source, data, recent in self._db.execute(
                "SELECT s.person_id, s.metric, s.source, sum(length(b.data)) + 40 * count(*),"
                " sum(CASE WHEN b.hour >= ? THEN length(b.data) + 40 ELSE 0 END)"
                " FROM series s JOIN blocks b ON b.series_id = s.id GROUP BY s.id",
                (year_ago,),
            ):
                part = parts.setdefault((person, metric, source), {"bytes": 0, "recent": 0, "rows": 0})
                part["bytes"] += data
                part["recent"] += recent
            for person, metric, source, extra, rows, data, recent in self._db.execute(
                # About 80 bytes a row besides its id and extra, measured on a real store.
                f"SELECT person_id, metric, source, extra, count(*), sum({row_size}),"
                f" sum(CASE WHEN measured_at >= ? THEN {row_size} ELSE 0 END)"
                " FROM measurements GROUP BY person_id, metric, source, extra",
                (year_ago,),
            ):
                part = parts.setdefault(
                    (person, metric, duplicates.origin(source, extra)), {"bytes": 0, "recent": 0, "rows": 0}
                )
                part["bytes"] += data
                part["recent"] += recent
                part["rows"] += rows
            compressed = self._db.execute(
                "SELECT value FROM settings WHERE key = 'compressed_before'"
            ).fetchone()
        return {
            "file": pages * size,
            "free": free * size,
            "compressed_before": int(compressed[0]) if compressed else None,
            "parts": [
                {"person_id": person, "metric": metric, "origin": origin, **part}
                for (person, metric, origin), part in parts.items()
            ],
        }

    def delete_person(self, person_id: str) -> None:
        """Delete a person and everything recorded about them, change log included."""
        with self._lock, self._transaction():
            self._delete_person(person_id)

    def delete_all(self) -> None:
        """Delete every person and every reading; links to entities go too, settings stay."""
        with self._lock, self._transaction():
            for (person_id,) in self._db.execute("SELECT id FROM persons").fetchall():
                self._delete_person(person_id)
            self._delete_person(None)
            self._db.execute("DELETE FROM changes")

    def _delete_person(self, person_id: str | None) -> None:
        ids = [r[0] for r in self._db.execute("SELECT id FROM series WHERE person_id IS ?", (person_id,))]
        for table, column in (
            ("rollups_minute", "series_id"),
            ("rollups_hour", "series_id"),
            ("blocks", "series_id"),
        ):
            self._db.executemany(f"DELETE FROM {table} WHERE {column} = ?", [(i,) for i in ids])
        for table in ("series", "measurements", "sleep_stages", "day_totals", "links"):
            self._db.execute(f"DELETE FROM {table} WHERE person_id IS ?", (person_id,))
        if person_id is not None:
            self._db.execute("DELETE FROM settings WHERE key = ?", (f"order:{person_id}",))
            # Ids are random hex: a match in the log is about this person.
            pattern = f"%{person_id}%"
            self._db.execute(
                "DELETE FROM changes WHERE target LIKE ? OR before LIKE ? OR after LIKE ?", (pattern,) * 3
            )
            self._db.execute("DELETE FROM persons WHERE id = ?", (person_id,))

    def compress(self, before: datetime, apply: bool = False) -> dict[str, int]:
        """Before a date, keep the hourly summaries of dense series and drop the samples: a day
        counter keeps one sample per hour and source, other series only their hourly rollups; day
        totals stay as counted, and a later order applies only after the date.
        Returns the bytes of samples it frees; changes nothing unless apply."""
        cutoff = to_ms(before)
        cutoff -= cutoff % series.HOUR_MS
        with self._lock:
            freed = self._db.execute(
                "SELECT coalesce(sum(length(data)), 0), count(*) FROM blocks WHERE hour < ?", (cutoff,)
            ).fetchone()
            minutes = self._db.execute(
                "SELECT count(*) FROM rollups_minute WHERE bucket < ?", (cutoff,)
            ).fetchone()[0]
            if not apply:
                return {"bytes": freed[0] + 40 * (freed[1] + minutes), "hours": freed[1]}
            with self._transaction():
                for series_id, metric, person_id, origin in self._db.execute(
                    "SELECT id, metric, person_id, source FROM series"
                ).fetchall():
                    rows = self._db.execute(
                        "SELECT hour, data FROM blocks WHERE series_id = ? AND hour < ?", (series_id, cutoff)
                    ).fetchall()
                    if not rows:
                        continue
                    self._db.execute(
                        "DELETE FROM blocks WHERE series_id = ? AND hour < ?", (series_id, cutoff)
                    )
                    if metric not in COUNTERS:
                        continue
                    # Days count samples by where they start: one sample per block keeps them.
                    # A running total keeps its last state of the hour, an amount its sum.
                    amounts = priority.is_amounts(origin)
                    hourly = []
                    for hour, data in rows:
                        spans = series.decode_spans(data)
                        if amounts:
                            # From the first start to the last end: the hours it covers stay covered.
                            first, last = spans[0][0], max(ms + d for ms, _, d in spans)
                            hourly.append(
                                (first, sum(raw for _, raw, _ in spans), min(last - first, 2**31 - 1))
                            )
                        else:
                            hourly.append((spans[-1][0], spans[-1][1], 0))
                    self._db.executemany(
                        "INSERT INTO blocks VALUES (?, ?, ?)",
                        [
                            (series_id, h, series.encode([(ms, raw, d)]))
                            for (h, _), (ms, raw, d) in zip(rows, hourly)
                        ],
                    )
                self._db.execute("DELETE FROM rollups_minute WHERE bucket < ?", (cutoff,))
                kept = self._db.execute(
                    "SELECT value FROM settings WHERE key = 'compressed_before'"
                ).fetchone()
                self._db.execute(
                    "INSERT OR REPLACE INTO settings VALUES ('compressed_before', ?)",
                    (str(max(cutoff, int(kept[0]) if kept else 0)),),
                )
                self._log("compress", str(cutoff), None, {"hours": freed[1]})
        return {"bytes": freed[0] + 40 * (freed[1] + minutes), "hours": freed[1]}

    def vacuum(self) -> None:
        """Give the space freed by deletions back to the disk."""
        with self._lock:
            self._db.execute("VACUUM")


def check_backup(path: Path | str) -> dict[str, Any]:
    """What a downloaded database holds, or ValueError if it is not one Local Health can open."""
    try:
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    except sqlite3.Error as err:
        raise ValueError(f"not a database: {err}") from err
    try:
        if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise ValueError("the database is damaged")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if not 1 <= version <= len(_MIGRATIONS):
            raise ValueError(f"not a Local Health database of a known version ({version})")
        persons = [r[0] for r in db.execute("SELECT name FROM persons ORDER BY name")]
        readings = db.execute("SELECT count(*) FROM measurements").fetchone()[0]
        hours = db.execute("SELECT count(*) FROM blocks").fetchone()[0]
    except sqlite3.DatabaseError as err:
        raise ValueError(f"not a Local Health database: {err}") from err
    finally:
        db.close()
    return {"version": version, "persons": persons, "readings": readings, "hours": hours}


def put_restore(path: Path | str) -> bool:
    """Put a checked backup waiting at path + ".restore" in place of the database, keeping the
    current one as ".bak"; the store must be closed. Returns whether there was one."""
    path = Path(path)
    waiting = path.with_name(path.name + ".restore")
    if not waiting.exists():
        return False
    for suffix in ("", "-wal", "-shm"):
        current = path.with_name(path.name + suffix)
        if current.exists():
            current.replace(path.with_name(path.name + ".bak" + suffix))
        elif suffix:
            path.with_name(path.name + ".bak" + suffix).unlink(missing_ok=True)
    waiting.replace(path)
    return True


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
