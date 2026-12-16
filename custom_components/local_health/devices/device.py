"""One paired device: Bluetooth sessions, attribution queue, notifications and statistics.

Nothing here depends on a model: protocols hand records over and kinds describe them.
"""

from __future__ import annotations

import asyncio
from collections import deque
from datetime import datetime, tzinfo
import logging
import time
from typing import Any

from bleak import BleakClient
from bleak.exc import BleakCharacteristicNotFoundError
from bleak_retry_connector import establish_connection

from homeassistant.components import bluetooth, persistent_notification
from homeassistant.components.bluetooth import (
    BluetoothCallbackMatcher,
    BluetoothChange,
    BluetoothScanningMode,
    BluetoothServiceInfoBleak,
)
from homeassistant.components.recorder.models import StatisticData, StatisticMeanType, StatisticMetaData
from homeassistant.components.recorder.statistics import async_add_external_statistics
from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store as HAStore
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from ..const import (
    CONF_ALWAYS_ASK,
    CONF_DEFAULT_PERSON,
    CONF_MODEL,
    CONF_NOTIFY,
    CONF_PANEL,
    CONF_PEOPLE,
    DOMAIN,
    EVENT_ATTRIBUTION,
    EVENT_FAILED,
    EVENT_IGNORED,
    EVENT_MEASUREMENT,
    SIGNAL_UPDATED,
)
from ..core.model import Measurement
from ..core.store import Store
from . import PROFILES
from .messages import text
from .profile import DeviceProfile

_LOGGER = logging.getLogger(__name__)

WAKE_WINDOW = 5
WAKE_COOLDOWN = 90
NEXT_ADVERT_TIMEOUT = 30


def record_id(record: dict[str, Any]) -> str:
    """Identify a measurement by its time and its sequence number or device user."""
    suffix = record.get("sequence", record.get("user", ""))
    return f"{int(datetime.fromisoformat(record['timestamp']).timestamp())}_{suffix}"


def statistic_id(person_id: str, metric: str) -> str:
    return f"{DOMAIN}:{person_id}_{metric}"


class Device(DataUpdateCoordinator[dict[str, Any]]):
    """One device: its sessions, its people and the measurements waiting for them."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        subentry: ConfigSubentry,
        store: Store,
        names: dict[str, str],
    ) -> None:
        super().__init__(hass, _LOGGER, name=f"Local Health ({subentry.title})")
        self.entry = entry
        self.subentry = subentry
        self.config = subentry.data
        self.title = subentry.title
        self.address: str = subentry.unique_id
        self.store = store
        self.profile: DeviceProfile = PROFILES[self.config[CONF_MODEL]]
        # The people this device measures, with their store id and optional device user.
        self.people: list[dict[str, Any]] = [
            {**p, "name": names.get(p["person_id"], "?")} for p in self.config.get(CONF_PEOPLE, [])
        ]
        self.device_id: str | None = None
        self.time_zone: tzinfo = dt_util.UTC

        self._unsubscribe_ble: CALLBACK_TYPE | None = None
        self._unsubscribe_actions: CALLBACK_TYPE = lambda: None
        self._sync_lock = asyncio.Lock()
        # Recent advert times per receiver, and when the last session ended (monotonic seconds).
        self._adverts: dict[str, deque[float]] = {}
        self._session_ended = 0.0
        self._state: HAStore[dict[str, Any]] = HAStore(hass, 1, f"{DOMAIN}.device.{subentry.subentry_id}")
        # Measurements waiting to be attributed, oldest first
        self.pending: list[dict[str, Any]] = []
        self.data: dict[str, Any] = {
            **dict.fromkeys(d.key for d in self.profile.kind.device_sensors),
            "battery": None,
            "last_synced": None,
            "latest_record": {},
            # Latest record per person id
            "persons": {},
        }

    async def async_setup(self) -> None:
        """Load pending measurements and listen for the device waking up."""
        self.time_zone = await dt_util.async_get_time_zone(self.hass.config.time_zone) or dt_util.UTC
        stored = await self._state.async_load() or {}
        self.pending = stored.get("pending", [])
        self.data["latest_record"] = stored.get("latest_record", {})
        self.data["last_synced"] = stored.get("last_synced")
        self.async_register_device()
        self._async_update_pending_notification()
        self._unsubscribe_actions = self.hass.bus.async_listen(
            "mobile_app_notification_action", self._async_handle_notification_action
        )
        # Proxies restore the last advertisement across restarts, and an unchanged one fires no callback.
        bluetooth.async_clear_advertisement_history(self.hass, self.address)
        self._unsubscribe_ble = bluetooth.async_register_callback(
            self.hass,
            self._async_handle_bluetooth_advertisement,
            BluetoothCallbackMatcher(address=self.address, connectable=True),
            BluetoothScanningMode.PASSIVE,
        )

    async def async_import(
        self, pending: list[dict[str, Any]], latest: dict[str, Any], last_synced: Any
    ) -> None:
        """Take over what a previous integration kept for this device."""
        self.pending = pending
        self.data["latest_record"] = latest
        self.data["last_synced"] = last_synced
        for record in pending:
            record.setdefault("id", record_id(record))
            await self._run(self.store.add_measurements, self._measurements(record))
        await self._async_save()

    @callback
    def _async_handle_bluetooth_advertisement(
        self, service_info: BluetoothServiceInfoBleak, change: BluetoothChange
    ) -> None:
        """The device advertises when it wakes up: open a session unless one is running."""
        _LOGGER.debug("Device %s advertised (rssi: %s)", self.address, service_info.rssi)
        if self.profile.wake_adverts and not self._woke(service_info.source):
            # Its adverts never change, so each one is only seen with the history cleared.
            bluetooth.async_clear_advertisement_history(self.hass, self.address)
            return
        if not self._sync_lock.locked():
            self.hass.async_create_task(self.async_sync_device())

    def _woke(self, source: str) -> bool:
        """Whether one receiver heard enough adverts in 5 s to mean the device is awake."""
        now = time.monotonic()
        times = self._adverts.setdefault(source, deque())
        times.append(now)
        while times[0] < now - WAKE_WINDOW:
            times.popleft()
        _LOGGER.debug(
            "Device %s: %d adverts in %d s through %s", self.address, len(times), WAKE_WINDOW, source
        )
        # A session wakes the screen, which keeps advertising fast for a while.
        return len(times) >= self.profile.wake_adverts and now - self._session_ended > WAKE_COOLDOWN

    async def _async_update_data(self) -> dict[str, Any]:
        await self.async_sync_device()
        return self.data

    async def async_sync_device(self) -> None:
        """Stay connected while the device is on, syncing each new measurement."""
        if self._sync_lock.locked():
            _LOGGER.debug("Session already open with %s, skipping", self.address)
            return
        async with self._sync_lock:
            try:
                await self._async_run_session()
            finally:
                # The devices send the same advertisement at every power-on, which
                # Home Assistant drops as unchanged unless the history is cleared.
                bluetooth.async_clear_advertisement_history(self.hass, self.address)

    async def _async_run_session(self) -> None:
        """Connect and let the model's protocol run the session until the device disconnects."""
        ble_device = bluetooth.async_ble_device_from_address(self.hass, self.address, connectable=True)
        if not ble_device and self.profile.wake_adverts:
            # Its history is cleared at every advert: wait for the next one.
            try:
                service_info = await bluetooth.async_process_advertisements(
                    self.hass,
                    lambda _info: True,
                    BluetoothCallbackMatcher(address=self.address, connectable=True),
                    BluetoothScanningMode.PASSIVE,
                    NEXT_ADVERT_TIMEOUT,
                )
                ble_device = service_info.device
            except TimeoutError:
                pass
        if not ble_device:
            _LOGGER.debug("Device %s not available in BLE cache", self.address)
            return

        disconnected = asyncio.Event()
        details = ble_device.details if isinstance(ble_device.details, dict) else {}
        _LOGGER.info("Connecting to %s through %s", self.address, details.get("source", "local adapter"))
        try:
            client = await establish_connection(
                BleakClient,
                ble_device,
                self.title,
                disconnected_callback=lambda _client: disconnected.set(),
                max_attempts=2,
                use_services_cache=False,
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Could not connect to %s (device likely asleep): %s", self.address, err)
            return

        try:
            await self.profile.run_session(self, client, disconnected)
        except BleakCharacteristicNotFoundError as err:
            # BlueZ can keep serving an incomplete GATT table; drop it so the next session rediscovers.
            _LOGGER.warning("Sync failed with %s, clearing its services cache: %s", self.address, err)
            try:
                await client.clear_cache()
            except Exception as clear_err:  # noqa: BLE001
                _LOGGER.debug("Could not clear the services cache of %s: %s", self.address, clear_err)
        except Exception as err:  # noqa: BLE001
            if client.is_connected:
                _LOGGER.warning("Sync failed with %s: %s", self.address, err, exc_info=True)
        finally:
            try:
                await client.disconnect()
            except Exception:  # noqa: BLE001
                pass
            # Only a session that connected wakes the screen; a failed attempt may retry at once.
            self._session_ended = time.monotonic()
            self._adverts.clear()
        _LOGGER.debug("Session with %s closed", self.address)

    # Records handed over by the protocol

    async def async_add_record(self, record: dict[str, Any]) -> None:
        """Store a record, then attribute it or queue it for a person."""
        kind = self.profile.kind
        record["kind"] = kind.key
        if kind.is_measurement(record):
            record["id"] = record_id(record)
            # Stored right away, unattributed: nothing measured is lost, even if never attributed.
            await self._run(self.store.add_measurements, self._measurements(record))
            if person_id := self._person_for(record):
                await self._async_attribute(record, person_id)
            elif self.people and all(r["id"] != record["id"] for r in self.pending):
                # A record read again after a lost acknowledgement is already waiting.
                self.pending.append(record)
                await self._async_save()
                self._async_update_pending_notification()
                await self._async_notify_phones(record)
            for description in kind.device_sensors:
                # A field the device did not measure this time keeps its last value.
                if record.get(description.key) is not None:
                    self.data[description.key] = record[description.key]
        self._async_fire(EVENT_MEASUREMENT, self.address, record)
        self.data["latest_record"] = record

    def _person_for(self, record: dict[str, Any]) -> str | None:
        if not (self.profile.device_users or self.profile.user_slots):
            return self.config.get(CONF_DEFAULT_PERSON)
        if record.get("user") and not self.config.get(CONF_ALWAYS_ASK):
            return next((p["person_id"] for p in self.people if p.get("device_user") == record["user"]), None)
        return None

    def _measurements(self, record: dict[str, Any], person_id: str | None = None) -> list[Measurement]:
        kind = self.profile.kind
        extra = {key: record[key] for key in (*kind.attributes, "raw_hex") if record.get(key) is not None}
        return [
            Measurement(
                id=f"{self.address}_{record['id']}_{metric}",
                metric=metric,
                value=record[field],
                measured_at=datetime.fromisoformat(record["timestamp"]),
                source=self.profile.manufacturer.lower(),
                person_id=person_id,
                device_id=self.address,
                session_id=f"{self.address}_{record['id']}",
                extra=extra,
            )
            for field, metric in kind.metrics.items()
            if record.get(field) is not None
        ]

    @callback
    def async_failed_reading(self, record: dict[str, Any]) -> None:
        """Note a reading the device flagged as failed in the activity log, and nowhere else."""
        self._async_fire(EVENT_FAILED, self.address, {**record, "kind": self.profile.kind.key})

    async def async_synced(self) -> None:
        """Note the end of a sync, keep the latest record across restarts and refresh the entities."""
        self.data["last_synced"] = datetime.now().isoformat()
        await self._async_save()
        self.async_set_updated_data(self.data)
        async_dispatcher_send(self.hass, SIGNAL_UPDATED)

    async def _async_save(self) -> None:
        await self._state.async_save(
            {
                "pending": self.pending,
                "latest_record": self.data["latest_record"],
                "last_synced": self.data["last_synced"],
            }
        )

    async def _run(self, function, *args):
        return await self.hass.async_add_executor_job(function, *args)

    # Attribution

    async def async_assign(self, rid: str | None, person_id: str | None) -> None:
        """Attribute a pending measurement (the oldest when rid is None); person_id None drops it."""
        record = next((r for r in self.pending if rid in (None, r["id"])), None)
        if record is None or (person_id and not any(p["person_id"] == person_id for p in self.people)):
            return
        self.pending.remove(record)
        await self._async_save()
        if person_id:
            await self._async_attribute(record, person_id)
        else:
            for measurement in self._measurements(record):
                try:
                    await self._run(self.store.delete_measurement, measurement.id)
                except KeyError:
                    pass
            self._async_fire(EVENT_IGNORED, self.address, record)
        self._async_update_pending_notification()
        await self._async_send_to_phones({"message": "clear_notification", "data": {"tag": record["id"]}})
        self.async_update_listeners()
        async_dispatcher_send(self.hass, SIGNAL_UPDATED)

    async def _async_attribute(self, record: dict[str, Any], person_id: str) -> None:
        """Give a measurement to a person and refresh their hourly statistics."""
        name = next((p["name"] for p in self.people if p["person_id"] == person_id), "?")
        for measurement in self._measurements(record):
            await self._run(self.store.reattribute, measurement.id, person_id)
        record["person"] = name
        self.data["persons"][person_id] = record
        self._async_fire(EVENT_ATTRIBUTION, self.address, record)
        await self._async_save()

        # Statistics carry the real measurement time, unlike state history.
        hour = datetime.fromisoformat(record["timestamp"]).replace(minute=0, second=0, microsecond=0)
        for statistic in self.profile.kind.statistics:
            metric = self.profile.kind.metrics[statistic.field]
            row = await self._run(self.store.hour_summary, person_id, metric, hour)
            if row is None:
                continue
            async_add_external_statistics(
                self.hass,
                StatisticMetaData(
                    mean_type=StatisticMeanType.ARITHMETIC,
                    has_sum=False,
                    name=f"{name} {self.title}{statistic.name_suffix}",
                    source=DOMAIN,
                    statistic_id=statistic_id(person_id, metric),
                    unit_class=statistic.unit_class,
                    unit_of_measurement=statistic.unit,
                ),
                [StatisticData(start=hour, mean=row["mean"], min=row["min"], max=row["max"])],
            )

    async def _async_notify_phones(self, record: dict[str, Any]) -> None:
        """Ask on each chosen phone who the measurement was for."""
        actions = [
            {
                "action": f"{DOMAIN}|{self.subentry.subentry_id}|{record['id']}|{person['person_id']}",
                "title": person["name"],
            }
            for person in self.people
        ] + [
            {
                "action": f"{DOMAIN}|{self.subentry.subentry_id}|{record['id']}|",
                "title": text(self.hass, "ignore"),
            }
        ]
        await self._async_send_to_phones(
            {
                "title": self.title,
                "message": text(self.hass, "notify_message", record),
                "data": {"tag": record["id"], "actions": actions},
            }
        )

    async def _async_send_to_phones(self, payload: dict[str, Any]) -> None:
        """Notify each chosen phone; a phone removed since must not break the sync."""
        for service in self.config.get(CONF_NOTIFY, []):
            try:
                await self.hass.services.async_call("notify", service, payload)
            except Exception as err:  # noqa: BLE001
                _LOGGER.warning("Could not notify %s: %s", service, err)

    async def _async_handle_notification_action(self, event: Event) -> None:
        """Apply a person or ignore button tapped on a phone."""
        parts = event.data.get("action", "").split("|")
        if len(parts) == 4 and parts[0] == DOMAIN and parts[1] == self.subentry.subentry_id:
            await self.async_assign(parts[2], parts[3] or None)

    @callback
    def _async_update_pending_notification(self) -> None:
        """Keep one Home Assistant notification listing what waits to be attributed."""
        notification_id = f"{DOMAIN}_{self.subentry.subentry_id}_pending"
        if not self.pending:
            persistent_notification.async_dismiss(self.hass, notification_id)
            return
        lines = [text(self.hass, "pending_line", record) for record in self.pending]
        if self.entry.options.get(CONF_PANEL, True):
            lines += ["", text(self.hass, "pending_link")]
        persistent_notification.async_create(
            self.hass,
            "\n".join(lines),
            title=f"{text(self.hass, 'pending_title')}: {self.title}",
            notification_id=notification_id,
        )

    @callback
    def async_pending(self) -> list[dict[str, Any]]:
        """Pending measurements as the panel shows them."""
        return [
            {"id": r["id"], "text": text(self.hass, "pending_value", r), "measured_at": r["timestamp"]}
            for r in self.pending
        ]

    # Events and registry

    @callback
    def _async_fire(self, event_type: str, device_identifier: str, record: dict[str, Any]) -> None:
        """Fire an event tied to the device, so it shows in its activity."""
        self.hass.bus.async_fire(
            event_type,
            {
                "device_id": self.device_id,
                "subentry_id": self.subentry.subentry_id,
                "device_address": self.address,
                "device_name": self.title,
                "model": self.profile.name,
                **record,
            },
        )

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, self.address)},
            name=self.title,
            manufacturer=self.profile.manufacturer,
            model=self.profile.name,
        )

    @callback
    def async_register_device(self) -> None:
        device = dr.async_get(self.hass).async_get_or_create(
            config_entry_id=self.entry.entry_id,
            config_subentry_id=self.subentry.subentry_id,
            identifiers={(DOMAIN, self.address)},
            name=self.title,
            manufacturer=self.profile.manufacturer,
            model=self.profile.name,
        )
        self.device_id = device.id

    async def async_unload(self) -> None:
        if self._unsubscribe_ble:
            self._unsubscribe_ble()
            self._unsubscribe_ble = None
        self._unsubscribe_actions()
