"""Describe device events in the activity log."""

from __future__ import annotations

from collections.abc import Callable

from homeassistant.components.logbook import LOGBOOK_ENTRY_MESSAGE, LOGBOOK_ENTRY_NAME
from homeassistant.core import Event, HomeAssistant, callback

from .const import DOMAIN, EVENT_ATTRIBUTION, EVENT_FAILED, EVENT_IGNORED, EVENT_MEASUREMENT
from .devices.messages import text


@callback
def async_describe_events(
    hass: HomeAssistant,
    async_describe_event: Callable[[str, str, Callable[[Event], dict[str, str]]], None],
) -> None:
    """Describe the measurement, attribution, ignore and failed reading events."""

    @callback
    def describe(event: Event) -> dict[str, str]:
        data = event.data
        name = data.get("person") if event.event_type == EVENT_ATTRIBUTION else data.get("device_name")
        return {
            LOGBOOK_ENTRY_NAME: name or "Local Health",
            LOGBOOK_ENTRY_MESSAGE: text(hass, event.event_type, dict(data)),
        }

    for event_type in (
        EVENT_MEASUREMENT,
        EVENT_ATTRIBUTION,
        EVENT_IGNORED,
        EVENT_FAILED,
    ):
        async_describe_event(DOMAIN, event_type, describe)
