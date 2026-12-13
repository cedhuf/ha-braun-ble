"""SQLite store: persons, discrete measurements, dense series and the change log.

Synchronous and thread-safe; Home Assistant code calls it from the executor.
Times are stored as integer milliseconds since the epoch, UTC.
"""

from __future__ import annotations

from collections.abc import Iterable
import csv
import io
from datetime import UTC, datetime, timedelta, tzinfo
import json
from pathlib import Path
import sqlite3
import threading
import time
from typing import Any
import uuid
import zipfile

from . import duplicates, series, sources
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
        self._load_rules()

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
                if self._rules and not self._admit(m):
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
            if self._rules and not self._admit(measurement):
                return False
            cursor = self._db.execute(
                "INSERT INTO measurements VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
                " ON CONFLICT(id) DO UPDATE SET value = excluded.value, measured_at = excluded.measured_at,"
                " received_at = excluded.received_at"
                " WHERE value != excluded.value OR measured_at != excluded.measured_at",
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
        with self._lock:
            rows = self._db.execute(
                f"SELECT metric, measured_at, value FROM measurements WHERE person_id = ?"
                f" AND metric IN ({marks}) AND measured_at >= ? ORDER BY measured_at",
                (person_id, *metrics, to_ms(since) if since else 0),
            ).fetchall()
        result: dict[str, list[list[float]]] = {m: [] for m in metrics}
        for row in rows:
            result[row["metric"]].append([row["measured_at"], row["value"]])
        return result

    def latest(self) -> list[dict[str, Any]]:
        """The most recent measurement of each person and metric, dense series included."""
        with self._lock:
            rows = self._db.execute(
                "SELECT person_id, metric, value, unit, max(measured_at) AS measured_at"
                " FROM measurements WHERE person_id IS NOT NULL GROUP BY person_id, metric"
            ).fetchall()
            dense = self._db.execute(
                "SELECT s.person_id, s.metric, s.unit, s.scale, b.data, max(b.hour)"
                " FROM series s JOIN blocks b ON b.series_id = s.id"
                f" WHERE s.person_id IS NOT NULL AND {_NOT_COUNTER} GROUP BY s.id"
            ).fetchall()
        latest = {(r["person_id"], r["metric"]): dict(r) for r in rows}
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
        """[bucket ms, mean] of a person's dense series of one metric, all sources together; none for
        day counters, whose daily rows are the chart."""
        with self._lock:
            rows = self._db.execute(
                "SELECT r.bucket - r.bucket % ? AS b, sum(r.mean * r.count) / sum(r.count)"
                " FROM rollups_hour r"
                " JOIN series s ON s.id = r.series_id WHERE s.person_id = ? AND s.metric = ?"
                f" AND r.bucket >= ? AND {_NOT_COUNTER} GROUP BY b ORDER BY b",
                (bucket_ms, person_id, metric, to_ms(since) if since else 0),
            ).fetchall()
        return [[row[0], row[1]] for row in rows]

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
        """Hourly summaries of one person's dense series of a metric, newest first."""
        with self._lock:
            rows = self._db.execute(
                "SELECT r.bucket AS hour, sum(r.count) AS count,"
                " sum(r.mean * r.count) / sum(r.count) AS mean, min(r.min) AS min, max(r.max) AS max,"
                " group_concat(DISTINCT s.source) AS sources"
                " FROM rollups_hour r JOIN series s ON s.id = r.series_id"
                " WHERE s.person_id = ? AND s.metric = ? AND r.bucket < ?"
                " GROUP BY r.bucket ORDER BY r.bucket DESC LIMIT ?",
                (person_id, metric, before_ms if before_ms is not None else 2**62, limit),
            ).fetchall()
        return [{**dict(r), "sources": r["sources"].split(",")} for r in rows]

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

    def _load_rules(self) -> None:
        rows = self._db.execute("SELECT * FROM rules").fetchall()
        self._rules = [dict(r) for r in rows]

    def rules(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._rules)

    def _day(self, ms: int):
        return from_ms(ms).astimezone(self._tz).date()

    def _rows(self, person_id: str, metric: str, start: int = 0, end: int = 2**62) -> list[dict[str, Any]]:
        return [
            dict(r)
            for r in self._db.execute(
                "SELECT id, value, measured_at, source, extra FROM measurements"
                " WHERE person_id = ? AND metric = ? AND measured_at BETWEEN ? AND ? ORDER BY measured_at",
                (person_id, metric, start, end),
            )
        ]

    def duplicates(self) -> list[duplicates.Group]:
        """Readings stored under two origins, except pairs a rule already settles."""
        with self._lock:
            keys = self._db.execute(
                "SELECT DISTINCT person_id, metric FROM measurements WHERE person_id IS NOT NULL"
            ).fetchall()
            found = [
                g
                for person_id, metric in keys
                for g in duplicates.find(person_id, metric, self._rows(person_id, metric), self._day)
            ]
        settled = {(r["person_id"], r["metric"], r["origin_a"], r["origin_b"]) for r in self._rules}
        return [g for g in found if (g.person_id, g.metric, g.origin_a, g.origin_b) not in settled]

    def settle(self, person_id: str, metric: str, origin_a: str, origin_b: str, preferred: str | None) -> int:
        """Keep both origins, or keep the preferred one: drop its duplicates now and from now on."""
        origin_a, origin_b = sorted((origin_a, origin_b))
        if preferred not in (None, origin_a, origin_b):
            raise ValueError(preferred)
        dropped = 0
        with self._lock, self._transaction():
            if preferred:
                other = origin_b if preferred == origin_a else origin_a
                rows = self._rows(person_id, metric)
                for group in duplicates.find(person_id, metric, rows, self._day):
                    if {group.origin_a, group.origin_b} != {origin_a, origin_b}:
                        continue
                    for a, b in group.pairs:
                        loser = a if a["origin"] == other else b
                        self._drop(loser["id"], "merge_duplicate")
                        dropped += 1
            self._db.execute(
                "INSERT OR REPLACE INTO rules VALUES (?, ?, ?, ?, ?, ?)",
                (person_id, metric, origin_a, origin_b, preferred, to_ms(datetime.now(UTC))),
            )
            self._log("rule", f"{person_id}:{metric}", None, [origin_a, origin_b, preferred])
            self._load_rules()
        return dropped

    def unsettle(self, person_id: str, metric: str, origin_a: str, origin_b: str) -> None:
        """Forget a rule; what it dropped stays in the change log."""
        with self._lock, self._transaction():
            self._db.execute(
                "DELETE FROM rules WHERE person_id = ? AND metric = ? AND origin_a = ? AND origin_b = ?",
                (person_id, metric, *sorted((origin_a, origin_b))),
            )
            self._log("unrule", f"{person_id}:{metric}", [origin_a, origin_b], None)
            self._load_rules()

    def _drop(self, measurement_id: str, operation: str) -> None:
        row = self._db.execute("SELECT * FROM measurements WHERE id = ?", (measurement_id,)).fetchone()
        self._db.execute("DELETE FROM measurements WHERE id = ?", (measurement_id,))
        self._log(operation, measurement_id, dict(row), None)

    def _admit(self, m: Measurement) -> bool:
        """Apply the duplicate rules to a reading about to be stored: False to skip it."""
        mine = duplicates.origin(m.source, m.extra)
        rules = [
            r
            for r in self._rules
            if r["preferred"]
            and r["person_id"] == m.person_id
            and r["metric"] == m.metric
            and mine in (r["origin_a"], r["origin_b"])
        ]
        if not rules:
            return True
        at = to_ms(m.measured_at)
        if m.metric in duplicates.DAILY:
            day = self._day(at)
            start = datetime.combine(day, datetime.min.time(), self._tz)
            near = [
                r
                for r in self._rows(m.person_id, m.metric, to_ms(start), to_ms(start + timedelta(days=1)) - 1)
                if self._day(r["measured_at"]) == day and r["id"] != m.id
            ]
        else:
            window = duplicates.WINDOW_MS
            near = [
                r
                for r in self._rows(m.person_id, m.metric, at - window, at + window)
                if r["id"] != m.id and duplicates.same_value(m.metric, m.value, r["value"])
            ]
        for rule in rules:
            other = rule["origin_b"] if mine == rule["origin_a"] else rule["origin_a"]
            twins = [r for r in near if duplicates.origin(r["source"], r["extra"]) == other]
            if not twins:
                continue
            if rule["preferred"] == other:
                return False
            for twin in twins:
                self._drop(twin["id"], "merge_duplicate")
        return True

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
        """Nights from a local date on, newest first, each with its stages: of every app that
        knows stages, the one that slept longest. In-bed time is stored, not shown."""
        with self._lock:
            rows = self._db.execute(
                "SELECT night, origin, start, end, stage FROM sleep_stages"
                " WHERE person_id = ? AND night >= ? AND stage != 'inbed' ORDER BY night DESC, start",
                (person_id, since),
            ).fetchall()
        apps: dict[tuple[str, str], list[list[Any]]] = {}
        for r in rows:
            apps.setdefault((r["night"], r["origin"]), []).append([r["start"], r["end"], r["stage"]])
        nights: dict[str, tuple[float, dict[str, Any]]] = {}
        for (night, origin), segments in apps.items():
            if not any(stage in ("core", "deep", "rem") for *_, stage in segments):
                continue
            asleep = sum(end - start for start, end, stage in segments if stage != "awake")
            if asleep > nights.get(night, (0, {}))[0]:
                nights[night] = (asleep, {"night": night, "origin": origin, "segments": segments})
        return [nights[night][1] for night in sorted(nights, reverse=True)]

    def day(self, person_id: str, start: datetime, end: datetime) -> list[dict[str, Any]]:
        """One person's readings between start and end, every metric, oldest first."""
        with self._lock:
            rows = self._db.execute(
                "SELECT metric, value, measured_at, source, extra FROM measurements"
                " WHERE person_id = ? AND measured_at >= ? AND measured_at < ? ORDER BY measured_at",
                (person_id, to_ms(start), to_ms(end)),
            ).fetchall()
        return [
            {
                "metric": r["metric"],
                "value": r["value"],
                "measured_at": r["measured_at"],
                "origin": duplicates.origin(r["source"], r["extra"]),
            }
            for r in rows
        ]

    def means(self, person_id: str, metrics: list[str], start: datetime, end: datetime) -> dict[str, float]:
        """Mean of each metric's readings between start and end; metrics without any are left out."""
        marks = ",".join("?" * len(metrics))
        with self._lock:
            rows = self._db.execute(
                f"SELECT metric, avg(value) FROM measurements WHERE person_id = ? AND metric IN ({marks})"
                " AND measured_at >= ? AND measured_at < ? GROUP BY metric",
                (person_id, *metrics, to_ms(start), to_ms(end)),
            ).fetchall()
        return {r[0]: r[1] for r in rows}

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

    def source(self, origin: str) -> tuple[str, str]:
        """(family, kind) of an origin: as recorded, else the default."""
        with self._lock:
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

    def counted_hours(self, person_id: str, metric: str, start: datetime, end: datetime) -> list[list[float]]:
        """A day counter hour by hour between start and end, [hour ms, amount], from the source
        with the largest total. Imported series hold amounts; integration series hold the day's
        running total as the sensor showed it, so their amounts are the rises between states."""
        assert metric in COUNTERS
        with self._lock:
            rows = self._db.execute(
                "SELECT id, source FROM series WHERE person_id = ? AND metric = ?", (person_id, metric)
            ).fetchall()
        best: dict[int, float] = {}
        for row in rows:
            hours: dict[int, float] = {}
            previous = 0.0
            for moment, value in self.samples(row["id"], start, end):
                ms = to_ms(moment)
                if row["source"].startswith("apple_health"):
                    amount = value
                else:
                    # A counter lower than before was reset or corrected: what it shows is new.
                    amount = value - previous if value >= previous else value
                    previous = value
                hours[ms - ms % series.HOUR_MS] = hours.get(ms - ms % series.HOUR_MS, 0) + amount
            if sum(hours.values()) > sum(best.values()):
                best = hours
        return [[hour, amount] for hour, amount in sorted(best.items())]

    def add_samples(
        self, series_id: int, samples: Iterable[tuple[datetime, float] | tuple[datetime, float, int]]
    ) -> list[datetime]:
        """Merge samples, (time, value) or (time, value, duration in ms), into their hourly blocks
        and rollups; return the hours touched."""
        with self._lock:
            scale = self._db.execute("SELECT scale FROM series WHERE id = ?", (series_id,)).fetchone()[0]
            by_hour: dict[int, list[series.Span]] = {}
            for moment, value, *duration in samples:
                ms = to_ms(moment)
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
        return [from_ms(hour) for hour in sorted(by_hour)]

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
