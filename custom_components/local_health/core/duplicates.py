"""Tell one reading stored twice through two paths, such as Withings itself and Withings via Apple Health."""

from __future__ import annotations

import json
from typing import Any

from .model import METRICS

WINDOW_MS = 5 * 60_000


def origin(source: str, extra: str | dict[str, Any] | None) -> str:
    """Where a reading came from: its source, and for an import the app and device behind it."""
    if isinstance(extra, str):
        extra = json.loads(extra)
    extra = extra or {}
    return "/".join(part for part in (source, extra.get("app"), extra.get("device")) if part)


def same_value(metric: str, a: float, b: float) -> bool:
    return abs(a - b) <= 0.01 * max(abs(a), abs(b)) + 1 / METRICS[metric].scale
