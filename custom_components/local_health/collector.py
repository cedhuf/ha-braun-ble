"""Finds health entities of other integrations and collects the linked ones into the store."""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Iterable
from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.components import persistent_notification
from homeassistant.components.recorder import get_instance, history
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, HomeAssistant, State, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util import dt as dt_util

from .const import DOMAIN, SIGNAL_UPDATED
from .core.discovery import measurement, recognize, session_sensors
from .core.model import COUNTERS, Measurement, on_scale
from .core.store import Store

_LOGGER = logging.getLogger(__name__)
NOTIFICATION_ID = f"{DOMAIN}_sources"


class Collector:
    def __init__(self, hass: HomeAssistant, store: Store, announce: bool = True) -> None:
        self.hass = hass
        self.store = store
        # Without the panel there is nowhere to link new entities, so nothing to announce.
        self._announce = announce
        self._links: dict[str, dict[str, Any]] = {}
        self._last: dict[str, float] = {}
        # Linked entity -> the timestamp sensors of the session its value is: (end, start).
        self._sessions: dict[str, tuple[str, str]] = {}
        self._unsubscribe: list[CALLBACK_TYPE] = []
        self._unsubscribe_states: CALLBACK_TYPE | None = None
        self._check = Debouncer(hass, _LOGGER, cooldown=10, immediate=False, function=self._async_announce)

    async def async_start(self) -> None:
        self._links = {link["entity_id"]: link for link in await self._run(self.store.links)}
        self._last = await self._run(self.store.last_values)
        self._track()
        self._unsubscribe.append(
            self.hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, self._async_registry_updated)
        )
        await self._async_announce()

    @callback
    def async_stop(self) -> None:
        for unsubscribe in self._unsubscribe:
            unsubscribe()
        if self._unsubscribe_states:
            self._unsubscribe_states()
        self._check.async_cancel()

    async def _run(self, function, *args):
        return await self.hass.async_add_executor_job(function, *args)

    # Discovery

    @callback
    def async_sources(self) -> list[dict[str, Any]]:
        """Recognised health entities grouped by config entry, with their link state."""
        groups: dict[str, dict[str, Any]] = {}
        for entry in er.async_get(self.hass).entities.values():
            if entry.disabled_by or not entry.config_entry_id:
                continue
            found = recognize(
                entry.platform, entry.unique_id, entry.original_device_class, entry.unit_of_measurement
            )
            if found is None:
                continue
            config_entry = self.hass.config_entries.async_get_entry(entry.config_entry_id)
            group = groups.setdefault(
                entry.config_entry_id,
                {
                    "config_entry_id": entry.config_entry_id,
                    "domain": entry.platform,
                    "title": config_entry.title if config_entry else entry.platform,
                    "entities": [],
                },
            )
            link = self._links.get(entry.entity_id)
            group["entities"].append(
                {
                    "entity_id": entry.entity_id,
                    "name": _friendly_name(self.hass, entry),
                    "metric": found.metric,
                    "daily": found.daily,
                    "person_id": link["person_id"] if link else None,
                }
            )
        return list(groups.values())

    @callback
    def _async_registry_updated(self, event: Event[er.EventEntityRegistryUpdatedData]) -> None:
        if event.data["action"] == "create":
            self._check.async_schedule_call()

    async def _async_announce(self) -> None:
        """Notify once per config entry that brings health entities nobody has linked yet."""
        if not self._announce:
            return
        seen = await self._run(self.store.seen_entries)
        new = [
            s
            for s in self.async_sources()
            if s["config_entry_id"] not in seen and not any(e["person_id"] for e in s["entities"])
        ]
        if not new:
            return
        found = ", ".join(f"{s['title']} ({len(s['entities'])})" for s in new)
        persistent_notification.async_create(
            self.hass,
            f"Health data found: {found}. [Open Local Health](/local-health/sources) to choose what to keep.",
            title="Local Health",
            notification_id=NOTIFICATION_ID,
        )
        await self._run(self.store.mark_seen, [s["config_entry_id"] for s in new])

    # Linking

    async def async_link(self, entity_ids: list[str], person_id: str) -> int:
        """Link recognised entities to a person, backfill what the recorder still holds."""
        sources = {e["entity_id"]: (s, e) for s in self.async_sources() for e in s["entities"]}
        links = [
            {
                "entity_id": entity_id,
                "config_entry_id": sources[entity_id][0]["config_entry_id"],
                "platform": sources[entity_id][0]["domain"],
                "metric": sources[entity_id][1]["metric"],
                "daily": sources[entity_id][1]["daily"],
                "person_id": person_id,
            }
            for entity_id in entity_ids
            if entity_id in sources
        ]
        await self._run(self.store.link, links)
        for link in links:
            self._links[link["entity_id"]] = link
        self._track()
        persistent_notification.async_dismiss(self.hass, NOTIFICATION_ID)
        added = await self._async_backfill([link["entity_id"] for link in links])
        async_dispatcher_send(self.hass, SIGNAL_UPDATED)
        return added

    async def async_unlink(self, entity_ids: list[str]) -> None:
        await self._run(self.store.unlink, entity_ids)
        for entity_id in entity_ids:
            self._links.pop(entity_id, None)
        self._track()
        async_dispatcher_send(self.hass, SIGNAL_UPDATED)

    async def _async_backfill(self, entity_ids: list[str]) -> int:
        recorder = get_instance(self.hass)
        end = dt_util.utcnow()
        start = end - timedelta(days=recorder.keep_days)

        async def changes(entity_id: str, initial: bool = False) -> list[State]:
            states = await recorder.async_add_executor_job(
                history.state_changes_during_period,
                self.hass,
                start,
                end,
                entity_id,
                False,
                False,
                None,
                initial,
            )
            return states.get(entity_id, [])

        dates = {
            # With the state at the start: a value early in the period may be dated by it.
            sensor: await changes(sensor, True)
            for sensor in {s for e in entity_ids for s in self._sessions.get(e, ())}
        }
        added = 0
        for entity_id in entity_ids:
            # The state at the start of the period would come back dated at that start.
            added += await self._async_store(await changes(entity_id), dates)
        return added

    # Collecting

    @callback
    def _track(self) -> None:
        registry = er.async_get(self.hass)
        self._sessions = {}
        for entity_id in self._links:
            if (entry := registry.async_get(entity_id)) and (
                ids := session_sensors(entry.platform, entry.unique_id)
            ):
                found = [registry.async_get_entity_id(entry.domain, entry.platform, i) for i in ids]
                if all(found):
                    self._sessions[entity_id] = (found[0], found[1])
        if self._unsubscribe_states:
            self._unsubscribe_states()
        self._unsubscribe_states = (
            async_track_state_change_event(self.hass, list(self._links), self._async_state_changed)
            if self._links
            else None
        )

    async def _async_state_changed(self, event: Event[EventStateChangedData]) -> None:
        if (state := event.data["new_state"]) and await self._async_store([state]):
            async_dispatcher_send(self.hass, SIGNAL_UPDATED)

    async def _async_store(self, states: Iterable[State], dates: dict[str, list[State]] | None = None) -> int:
        """Turn states of linked entities into measurements; return how many were new. dates holds
        the history of dating sensors for states from the past; live ones read the current state."""
        added = 0
        for state in states:
            if not (link := self._links.get(state.entity_id)):
                continue
            changed, start = state.last_changed, None
            if session := self._sessions.get(state.entity_id):
                changed, start = (_shown_at(self.hass, sensor, state, dates) for sensor in session)
                if changed is None or start is None:
                    _LOGGER.debug("Skipping %s: its session has no time", state.entity_id)
                    continue
            if (m := self._measurement(link, state, changed)) is None:
                continue
            if start:
                added += await self._run(self.store.put_session, m, start.isoformat())
                continue
            if link["daily"]:
                added += await self._run(self.store.put_daily, m)
                if m.metric in COUNTERS:
                    # The running total as the sensor showed it: the day's detail, hour by hour.
                    series_id = await self._run(
                        self.store.series_id, m.person_id, m.metric, link["platform"], True
                    )
                    sample = (changed, on_scale(m.metric, m.value))
                    await self._run(self.store.add_samples, series_id, [sample])
                    await self._run(
                        self.store.refresh_totals,
                        m.person_id,
                        m.metric,
                        [dt_util.as_local(changed).date()],
                    )
            elif self._last.get(state.entity_id) != m.value:
                # A restored or repeated state carries no new reading.
                added += len(await self._run(self.store.add_measurements, [m]))
            self._last[state.entity_id] = m.value
        return added

    def _measurement(self, link: dict[str, Any], state: State, changed: datetime) -> Measurement | None:
        if state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
        m = measurement(
            link,
            state.entity_id,
            state.state,
            state.attributes.get("unit_of_measurement"),
            changed,
            dt_util.get_default_time_zone(),
        )
        if m is None:
            _LOGGER.debug("Skipping %s: %s %s", state.entity_id, state.state, link["metric"])
        return m


def _shown_at(
    hass: HomeAssistant, sensor: str, state: State, dates: dict[str, list[State]] | None
) -> datetime | None:
    """The time a timestamp sensor showed when state was written: its state then, from dates for a
    past state, else its current one. A coordinator writes all its sensors at once, so a second's
    slack covers the order they are written in."""
    if dates is None:
        shown = hass.states.get(sensor)
    else:
        history = dates.get(sensor, [])
        times = [s.last_updated for s in history]
        index = bisect_right(times, state.last_updated + timedelta(seconds=1))
        shown = history[index - 1] if index else None
    return dt_util.parse_datetime(shown.state) if shown else None


def _friendly_name(hass: HomeAssistant, entry: er.RegistryEntry) -> str:
    if state := hass.states.get(entry.entity_id):
        return state.attributes.get("friendly_name", entry.entity_id)
    return entry.name or entry.original_name or entry.entity_id
