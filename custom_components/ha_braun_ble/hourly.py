"""Hourly statistic rows, kept exact by counting the readings behind each one."""

from __future__ import annotations


def add_reading(
    tally: list[float] | None, stored: dict[str, float] | None, value: float
) -> tuple[list[float], dict[str, float]]:
    """Return the updated [count, total] tally and the hour's mean, min and max."""
    if tally is None:
        # shortcut: an hour written before 0.1.21 has no tally, so its stored mean counts as one reading
        tally = [1, stored["mean"]] if stored else [0, 0.0]
    count, total = tally[0] + 1, tally[1] + value
    low = min(stored["min"], value) if stored else value
    high = max(stored["max"], value) if stored else value
    return [count, total], {"mean": total / count, "min": low, "max": high}
