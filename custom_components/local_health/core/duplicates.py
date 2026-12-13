"""Tell one reading stored twice through two paths, such as Withings itself and Withings via Apple Health."""

from __future__ import annotations

import json
from typing import Any

from .model import METRICS

WINDOW_MS = 5 * 60_000
# One value per day: two origins on the same day are two counts that compete, not a copy.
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
