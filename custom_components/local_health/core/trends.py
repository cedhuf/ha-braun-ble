"""Trends: a metric whose last measurements all left the range of the ones before. One rule
for every metric, documented in docs/src/content/docs/guides/trends.md."""

from __future__ import annotations

# The last RECENT measurements against the BASE before them; a day for daily and dense metrics.
RECENT, BASE = 3, 7
# A metric last measured longer ago than this has no trend.
FRESH_DAYS = 30


def change(values: list[float]) -> int:
    """1 when the last RECENT values, oldest first, are all above every one of the BASE before
    them, -1 when all below, else 0 (too few values included). Without noise, by chance alone,
    one metric in 60."""
    if len(values) < RECENT + BASE:
        return 0
    base, recent = values[-(RECENT + BASE) : -RECENT], values[-RECENT:]
    if min(recent) > max(base):
        return 1
    if max(recent) < min(base):
        return -1
    return 0
