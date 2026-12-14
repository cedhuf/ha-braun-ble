"""What the data page does to the store as a whole: size, compression, deletion, restore."""

from __future__ import annotations

from collections.abc import Iterable
import csv
import io
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
import sqlite3
from typing import Any

from . import duplicates, series
from .migrations import MIGRATIONS
from .model import COUNTERS, METRICS
from .series import from_ms, to_ms


class DataAdmin:
    """Mixed into Store: uses its connection, lock and transactions."""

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
            compressed = self._compressed_before()
        return {
            "file": pages * size,
            "free": free * size,
            "compressed_before": compressed or None,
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
            # Hours before an earlier compression hold only what it kept.
            done = self._compressed_before()
            freed = self._db.execute(
                "SELECT coalesce(sum(length(data)), 0), count(*) FROM blocks WHERE hour >= ? AND hour < ?",
                (done, cutoff),
            ).fetchone()
            minutes = self._db.execute(
                "SELECT count(*) FROM rollups_minute WHERE bucket >= ? AND bucket < ?", (done, cutoff)
            ).fetchone()[0]
            if not apply:
                return {"bytes": freed[0] + 40 * (freed[1] + minutes), "hours": freed[1]}
            with self._transaction():
                for series_id, metric, running_total in self._db.execute(
                    "SELECT id, metric, running_total FROM series"
                ).fetchall():
                    rows = self._db.execute(
                        "SELECT hour, data FROM blocks WHERE series_id = ? AND hour >= ? AND hour < ?",
                        (series_id, done, cutoff),
                    ).fetchall()
                    if not rows:
                        continue
                    self._db.execute(
                        "DELETE FROM blocks WHERE series_id = ? AND hour >= ? AND hour < ?",
                        (series_id, done, cutoff),
                    )
                    if metric not in COUNTERS:
                        continue
                    # Days count samples by where they start: one sample per block keeps them.
                    # A running total keeps its last state of the hour, an amount its sum.
                    hourly = []
                    for hour, data in rows:
                        spans = series.decode_spans(data)
                        if not running_total:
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
                self._db.execute(
                    "INSERT OR REPLACE INTO settings VALUES ('compressed_before', ?)",
                    (str(max(cutoff, done)),),
                )
                self._log("compress", str(cutoff), None, {"hours": freed[1]})
        return {"bytes": freed[0] + 40 * (freed[1] + minutes), "hours": freed[1]}

    def _compressed_before(self) -> int:
        """Ms before which only hourly summaries are kept, 0 if never compressed; under the lock."""
        row = self._db.execute("SELECT value FROM settings WHERE key = 'compressed_before'").fetchone()
        return int(row[0]) if row else 0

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
        if not 1 <= version <= len(MIGRATIONS):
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
