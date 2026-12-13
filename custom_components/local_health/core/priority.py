"""Which source counts when several measured the same thing: chosen at read time, so changing
the order later corrects the whole history.

A source ranks by its place in the person's order (families, per metric or for all), then by
kind: a device before a phone before an app.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Callable, Iterable

from .series import HOUR_MS
from .sources import APP, DEVICE, PHONE

KIND_RANK = {DEVICE: 0, PHONE: 1, APP: 2}
# Origins whose counter samples are amounts over an interval; integrations hold running totals.
AMOUNT_PATHS = ("apple_health", "apple_health_legacy", "google_takeout")

Rank = tuple[int, int, str]


def ranker(order: dict[str, list[str]], metric: str, describe: Callable[[str], tuple[str, str]]):
    """A sort key for origins: order is {"*": [families], metric: [families]}, the metric's own
    list first; describe gives an origin's (family, kind)."""
    families = [*order.get(metric, []), *order.get("*", [])]

    def rank(origin: str) -> Rank:
        family, kind = describe(origin)
        place = families.index(family) if family in families else len(families)
        return place, KIND_RANK.get(kind, len(KIND_RANK)), family

    return rank


def is_amounts(origin: str) -> bool:
    return origin.split("/", 1)[0] in AMOUNT_PATHS


def spans(
    origin: str, samples: Iterable[tuple[int, float, int]], day_start: int
) -> list[tuple[int, int, float]]:
    """(start ms, end ms, amount) of a counter series. An integration's running total becomes the
    rise since the previous state, over the time since it; a total lower than before was reset."""
    if is_amounts(origin):
        return [(ms, ms + duration, value) for ms, value, duration in samples]
    out, previous, since = [], 0.0, day_start
    for ms, value, _ in samples:
        if ms < since:
            continue
        amount = value - previous if value >= previous else value
        out.append((since, ms, amount))
        previous, since = value, ms
    return out


def count(ranked: list[list[tuple[int, int, float]]], bucket_ms: int) -> tuple[dict[int, float], list[float]]:
    """Amounts per bucket and per source, sources best first. A source that counted anything in an
    hour takes that whole hour: worse sources count only the part of their intervals outside it.
    Checked against the Apple Health app on five days of one person: the same totals, to 0.4 %.
    Intervals with nothing counted take nothing: a band left on the table writes zero every hour."""
    covered: list[tuple[int, int]] = []
    buckets: dict[int, float] = {}
    totals = []
    for intervals in ranked:
        total = 0.0
        for start, end, amount in intervals:
            share = _uncovered(covered, start, end)
            if share:
                # By its last moment: a running total's rise belongs to the state that shows it.
                at = end - 1 if end > start else start
                buckets[at - at % bucket_ms] = buckets.get(at - at % bucket_ms, 0) + amount * share
                total += amount * share
        totals.append(total)
        covered = _union(covered, [hour for s, e, amount in intervals if amount for hour in _hours(s, e)])
    return buckets, totals


def _hours(start: int, end: int) -> list[tuple[int, int]]:
    """The whole hours an interval touches."""
    first = start - start % HOUR_MS
    return [(h, h + HOUR_MS) for h in range(first, max(end, start + 1), HOUR_MS)]


def _uncovered(covered: list[tuple[int, int]], start: int, end: int) -> float:
    """Share of [start, end) outside covered (sorted, disjoint); 1 or 0 for an instant."""
    if end <= start:
        i = bisect_right(covered, (start, 2**62)) - 1
        return 0.0 if i >= 0 and covered[i][0] <= start < covered[i][1] else 1.0
    free = end - start
    i = max(bisect_right(covered, (start, 2**62)) - 1, 0)
    while i < len(covered) and covered[i][0] < end:
        free -= max(0, min(end, covered[i][1]) - max(start, covered[i][0]))
        i += 1
    return free / (end - start)


def _union(a: list[tuple[int, int]], b: list[tuple[int, int]]) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for s, e in sorted([*a, *((s, e) for s, e in b if e > s)]):
        if out and s <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], e))
        else:
            out.append((s, e))
    return out
