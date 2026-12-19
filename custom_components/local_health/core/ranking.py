"""The store's sources and their order: which source each reading counts from (see priority)."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime, timedelta
import json
from typing import Any

from . import duplicates, priority, series, sources
from .model import COUNTERS, DAILY, METRICS
from .series import to_ms


class Ranking:
    """Mixed into Store: uses its connection, lock and transactions."""

    # {origin: (family, kind)} as recorded: ranking looks one up per row, the table is small.
    _sources: dict[str, tuple[str, str]] | None = None

    def put_sources(self, found: dict[str, tuple[str, str]]) -> None:
        """Record the family and kind of origins, keeping what the user set."""
        with self._lock, self._transaction():
            self._db.executemany(
                "INSERT INTO sources (origin, family, kind) VALUES (?, ?, ?)"
                " ON CONFLICT (origin) DO UPDATE SET family = excluded.family, kind = excluded.kind"
                " WHERE by_user = 0",
                [(origin, family, kind) for origin, (family, kind) in found.items()],
            )
            self._sources = None

    def set_source(self, origin: str, family: str, kind: str) -> None:
        """The user's family and kind for an origin, which later imports keep."""
        self.set_kind({origin: family}, kind)

    def set_kind(self, origins: dict[str, str], kind: str) -> None:
        """The user's kind for some origins, {origin: family}, which later imports keep."""
        if kind not in sources.KINDS:
            raise ValueError(f"unknown kind {kind}")
        with self._lock, self._transaction():
            self._db.executemany(
                "INSERT OR REPLACE INTO sources VALUES (?, ?, ?, 1)",
                [(origin, family, kind) for origin, family in origins.items()],
            )
            self._sources = None
            marks = ",".join("?" * len(origins))
            # Only the day counters these origins counted in.
            touched = self._db.execute(
                f"SELECT DISTINCT person_id, metric FROM series WHERE source IN ({marks})", list(origins)
            ).fetchall()
        for person_id, metric in touched:
            if person_id and metric in COUNTERS:
                self.refresh_totals(person_id, metric)

    def source(self, origin: str) -> tuple[str, str]:
        """(family, kind) of an origin: as recorded, else the default."""
        with self._lock:
            return self._source(origin)

    def _source(self, origin: str) -> tuple[str, str]:
        if self._sources is None:
            self._sources = {
                r[0]: (r[1], r[2]) for r in self._db.execute("SELECT origin, family, kind FROM sources")
            }
        return self._sources.get(origin) or sources.default(origin)

    def order(self, person_id: str) -> dict[str, list[str]]:
        """A person's order of families: {"*": [...], metric: [...]}, best first."""
        value = self.setting(f"order:{person_id}")
        return json.loads(value) if value else {}

    def set_order(self, person_id: str, order: dict[str, list[str]]) -> None:
        """Change which sources count for a person, and recount the history of the day counters
        whose order changed."""
        before = self.order(person_id)
        self.set_setting(f"order:{person_id}", json.dumps(order))
        everything = before.get("*") != order.get("*")
        for metric in COUNTERS:
            if everything or before.get(metric) != order.get(metric):
                self.refresh_totals(person_id, metric)

    def ranked_sources(self, person_id: str) -> list[dict[str, Any]]:
        """The metrics of a person that several families measured, each with its families
        best-ranked first: what the order applies to, without counting anything."""
        ranked = {}
        with self._lock:
            for metric, origins in self._origins(person_id).items():
                rank = self._ranker(person_id, metric)
                families: dict[str, dict[str, Any]] = {}
                for origin in sorted(origins, key=rank):
                    family, kind = self._source(origin)
                    families.setdefault(family, {"family": family, "kind": kind, "origins": []})
                    families[family]["origins"].append(origin)
                if len(families) > 1:
                    ranked[metric] = list(families.values())
        return [{"metric": m, "families": f} for m, f in sorted(ranked.items())]

    def _origins(self, person_id: str) -> dict[str, set[str]]:
        """{metric: origins} of the metrics the order applies to; under the lock."""
        found: dict[str, set[str]] = {}
        for metric, origin in self._db.execute(
            "SELECT metric, source FROM series WHERE person_id = ?", (person_id,)
        ):
            found.setdefault(metric, set()).add(origin)
        ranked = sorted(DAILY - COUNTERS.keys())
        for metric, source, extra in self._db.execute(
            "SELECT DISTINCT metric, source, extra FROM measurements WHERE person_id = ?"
            f" AND metric IN ({','.join('?' * len(ranked))})",
            (person_id, *ranked),
        ):
            found.setdefault(metric, set()).add(duplicates.origin(source, extra))
        for (origin,) in self._db.execute(
            "SELECT DISTINCT origin FROM sleep_stages WHERE person_id = ?", (person_id,)
        ):
            found.setdefault("sleep_session", set()).add(origin)
        return found

    def conflicts(self, person_id: str, metric: str) -> list[dict[str, Any]]:
        """The families that measured a metric at the same time (the same hour for series, the
        same day for daily values, the same night for sleep), best-ranked first; empty if none."""
        with self._lock:
            times: dict[str, dict[str, set[int | str]]] = {}
            for name, origin, hour in self._db.execute(
                "SELECT s.metric, s.source, b.hour FROM series s JOIN blocks b ON b.series_id = s.id"
                " WHERE s.person_id = ? AND s.metric = ?",
                (person_id, metric),
            ):
                times.setdefault(name, {}).setdefault(origin, set()).add(hour)
            for name, source, extra, at in self._db.execute(
                "SELECT metric, source, extra, measured_at FROM measurements"
                " WHERE person_id = ? AND metric = ?",
                (person_id, metric),
            ):
                if name in DAILY and name not in COUNTERS:
                    origin = duplicates.origin(source, extra)
                    times.setdefault(name, {}).setdefault(origin, set()).add(self._day(at).isoformat())
            if metric == "sleep_session":
                for night, origin in self._db.execute(
                    "SELECT DISTINCT night, origin FROM sleep_stages"
                    " WHERE person_id = ? AND stage != 'inbed'",
                    (person_id,),
                ):
                    # A night's stages rank with its sleep: one place to order both.
                    times.setdefault("sleep_session", {}).setdefault(origin, set()).add(night)
            found = []
            for name, origins in times.items():
                rank = self._ranker(person_id, name)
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
                        "metric": name,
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
            if r["metric"] not in DAILY:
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
        for series_id, origin, scale, running_total in self._db.execute(
            "SELECT id, source, scale, running_total FROM series WHERE person_id = ? AND metric = ?",
            (person_id, metric),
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
                by_origin[origin] = priority.spans(samples, start, running_total)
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
            frozen = self._compressed_before()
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
