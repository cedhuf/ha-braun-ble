"""Find one reading stored twice through two paths, such as Withings itself and Withings via Apple Health."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date
import json
from typing import Any

from .model import METRICS

WINDOW_MS = 5 * 60_000
# One value per day: two origins on the same day are the same day counted twice.
DAILY = {
    "steps",
    "active_energy",
    "distance",
    "floors",
    "sleep_session",
    "sleep_deep",
    "sleep_rem",
    "sleep_light",
    "sleep_awake",
    "sleep_score",
    "apnea_hypopnea_index",
    "sleep_in_bed",
    "sleep_latency",
    "sleep_after_wake",
    "total_energy",
    "elevation",
    "activity_light",
    "activity_moderate",
    "activity_vigorous",
}


def origin(source: str, extra: str | dict[str, Any] | None) -> str:
    """Where a reading came from: its source, and the app behind it for an import."""
    if isinstance(extra, str):
        extra = json.loads(extra)
    app = (extra or {}).get("app")
    return f"{source}/{app}" if app else source


def same_value(metric: str, a: float, b: float) -> bool:
    return abs(a - b) <= 0.01 * max(abs(a), abs(b)) + 1 / METRICS[metric].scale


@dataclass
class Group:
    """Readings of one metric for one person found under two origins."""

    person_id: str
    metric: str
    origin_a: str
    origin_b: str
    # (row of origin_a, row of origin_b)
    pairs: list[tuple[dict[str, Any], dict[str, Any]]] = field(default_factory=list)


def find(
    person_id: str, metric: str, rows: Iterable[dict[str, Any]], day_of: Callable[[int], date]
) -> list[Group]:
    """Pair readings of different origins; rows are oldest first and each is paired once."""
    rows = [{**r, "origin": origin(r["source"], r["extra"])} for r in rows]
    groups: dict[tuple[str, str], Group] = {}

    def pair(x: dict[str, Any], y: dict[str, Any]) -> None:
        a, b = sorted((x, y), key=lambda r: r["origin"])
        key = (a["origin"], b["origin"])
        groups.setdefault(key, Group(person_id, metric, *key)).pairs.append((a, b))

    if metric in DAILY:
        by_day: dict[date, list[dict[str, Any]]] = {}
        for r in rows:
            by_day.setdefault(day_of(r["measured_at"]), []).append(r)
        for day_rows in by_day.values():
            first = {}
            for r in day_rows:
                first.setdefault(r["origin"], r)
            kept = list(first.values())
            for i, x in enumerate(kept):
                for y in kept[i + 1 :]:
                    pair(x, y)
        return list(groups.values())

    used: set[str] = set()
    for i, x in enumerate(rows):
        if x["id"] in used:
            continue
        for y in rows[i + 1 :]:
            if y["measured_at"] - x["measured_at"] > WINDOW_MS:
                break
            twin = y["origin"] != x["origin"] and same_value(metric, x["value"], y["value"])
            if twin and y["id"] not in used:
                used.update((x["id"], y["id"]))
                pair(x, y)
                break
    return list(groups.values())
