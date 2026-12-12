"""Texts the devices write themselves: activity log, notifications, pending sensor.

Home Assistant only translates entity and flow strings, so these follow the server language.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from ..const import EVENT_ATTRIBUTION, EVENT_FAILED, EVENT_IGNORED, EVENT_MEASUREMENT
from .kinds import KINDS

TEXTS = {
    "en": {
        EVENT_MEASUREMENT: "measured {value}{details}",
        EVENT_ATTRIBUTION: "was attributed {value}, measured {time}",
        EVENT_IGNORED: "ignored the {value} measurement from {time}",
        EVENT_FAILED: "showed {value} instead of a temperature",
        "notify_message": "{value} measured {time}{details}. Who was it for?",
        "ignore": "Ignore",
        "pending_title": "Measurements to attribute",
        "no_pending": "None",
        "pending_value": "{value} · {time}",
        "pending_line": "- {value}, {time}",
        "pending_link": "[Open Local Health](/local-health)",
    },
    "fr": {
        EVENT_MEASUREMENT: "a mesuré {value}{details}",
        EVENT_ATTRIBUTION: "s'est vu attribuer {value}, mesurés le {time}",
        EVENT_IGNORED: "a ignoré la mesure de {value} du {time}",
        EVENT_FAILED: "a affiché {value} au lieu d'une température",
        "notify_message": "{value} mesurés le {time}{details}. Pour qui ?",
        "ignore": "Ignorer",
        "pending_title": "Mesures à attribuer",
        "no_pending": "Aucune",
        "pending_value": "{value} · {time}",
        "pending_line": "- {value}, le {time}",
        "pending_link": "[Ouvrir Local Health](/local-health)",
    },
}


def _language(hass: HomeAssistant) -> str:
    return "fr" if hass.config.language.startswith("fr") else "en"


def text(hass: HomeAssistant, key: str, record: dict[str, Any] | None = None, **values: str) -> str:
    """Return a text in the server language, filled with a record's value and time."""
    if record is not None:
        # Records stored before kinds existed are temperatures.
        kind = KINDS[record.get("kind", "temperature")]
        values["value"] = kind.format_value(record, _language(hass), hass.config.units.temperature_unit)
        values["details"] = kind.format_details(record, _language(hass))
        values["time"] = ""
        if timestamp := record.get("timestamp"):
            # Day first in French; English spells the month out to stay unambiguous.
            fmt = "%d/%m %H:%M" if _language(hass) == "fr" else "%b %d %H:%M"
            values["time"] = dt_util.as_local(datetime.fromisoformat(timestamp)).strftime(fmt)
    return TEXTS[_language(hass)][key].format(**values)
