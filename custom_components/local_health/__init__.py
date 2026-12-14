"""Local Health: permanent local storage of health measurements."""

from __future__ import annotations

import logging

from dataclasses import dataclass, field

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.util import dt as dt_util
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_send

from .collector import Collector
from .const import CONF_DISABLED, CONF_PANEL, DATABASE, DOMAIN, SIGNAL_UPDATED, SUBENTRY_DEVICE
from .core.model import COUNTERS
from .core.admin import put_restore
from .core.store import Store
from .devices.device import Device
from .migrate import async_import_legacy, async_merge_import_duplicates
from .panel import async_register_panel, async_remove_panel
from .transfer import async_wait_import

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.BUTTON, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


@dataclass
class LocalHealthData:
    store: Store
    collector: Collector
    devices: dict[str, Device] = field(default_factory=dict)


type LocalHealthConfigEntry = ConfigEntry[LocalHealthData]


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    async def sync(call: ServiceCall) -> None:
        for entry in hass.config_entries.async_loaded_entries(DOMAIN):
            for device in entry.runtime_data.devices.values():
                await device.async_sync_device()

    hass.services.async_register(DOMAIN, "sync", sync)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: LocalHealthConfigEntry) -> bool:
    """Open the store, take over legacy devices, start devices and collection, show the panel."""
    tz = dt_util.get_default_time_zone()
    if await hass.async_add_executor_job(put_restore, hass.config.path(DATABASE)):
        _LOGGER.warning("Restored the database from a backup; the previous one is kept as health.db.bak")
    store = await hass.async_add_executor_job(Store, hass.config.path(DATABASE), tz)
    try:
        return await _async_start(hass, entry, store)
    except BaseException:
        await hass.async_add_executor_job(store.close)
        raise


async def _async_start(hass: HomeAssistant, entry: LocalHealthConfigEntry, store: Store) -> bool:
    panel = entry.options.get(CONF_PANEL, True)
    entry.runtime_data = LocalHealthData(store, Collector(hass, store, announce=panel))
    imported = await async_import_legacy(hass, entry, store)
    await async_merge_import_duplicates(hass, entry, store)
    # Once: copies stored before they were caught at write.
    if not await hass.async_add_executor_job(store.setting, "copies_dropped"):
        dropped = await hass.async_add_executor_job(store.drop_copies)
        await hass.async_add_executor_job(store.set_setting, "copies_dropped", str(dropped))
    if not await hass.async_add_executor_job(store.setting, "totals_built"):
        entry.async_create_background_task(hass, _async_build_totals(hass, store), "local_health_totals")

    names = {p["id"]: p["name"] for p in await hass.async_add_executor_job(store.persons)}
    for subentry in entry.get_subentries_of_type(SUBENTRY_DEVICE):
        if subentry.data.get(CONF_DISABLED):
            continue
        device = Device(hass, entry, subentry, store, names)
        await device.async_setup()
        if kept := imported.get(subentry.subentry_id):
            await device.async_import(kept["pending"], kept["latest"], kept["last_synced"])
        entry.runtime_data.devices[subentry.subentry_id] = device

    _async_remove_stale_entities(hass, entry)
    for flow in hass.config_entries.flow.async_progress_by_handler(DOMAIN):
        if flow["context"].get("unique_id") in {d.address for d in entry.runtime_data.devices.values()}:
            hass.config_entries.flow.async_abort(flow["flow_id"])
    await entry.runtime_data.collector.async_start()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    if panel:
        await async_register_panel(hass)
    else:
        # The websocket API stays until Home Assistant restarts: aiohttp routes cannot be removed.
        async_remove_panel(hass)
    return True


async def _async_build_totals(hass: HomeAssistant, store: Store) -> None:
    """Once: count every day of the day counters from their samples, as the priority says."""
    for person in await hass.async_add_executor_job(store.persons):
        for metric in COUNTERS:
            await hass.async_add_executor_job(store.refresh_totals, person["id"], metric)
    await hass.async_add_executor_job(store.set_setting, "totals_built", "1")
    async_dispatcher_send(hass, SIGNAL_UPDATED)


@callback
def _async_remove_stale_entities(hass: HomeAssistant, entry: LocalHealthConfigEntry) -> None:
    """Drop the entities of people taken off a device."""
    ent_reg = er.async_get(hass)
    for subentry_id, device in entry.runtime_data.devices.items():
        kind = device.profile.kind
        keys = [d.key for d in (*kind.device_sensors, *device.profile.common_sensors)]
        expected = {f"{device.address}_{key}" for key in (*keys, "pending", "ignore")}
        for person in device.people:
            prefix = f"{device.address}_{person['person_id']}_"
            expected |= {prefix + d.key for d in kind.person_sensors} | {prefix + "assign"}
        for entity in er.async_entries_for_config_entry(ent_reg, entry.entry_id):
            if entity.config_subentry_id == subentry_id and entity.unique_id not in expected:
                ent_reg.async_remove(entity.entity_id)


async def _async_reload(hass: HomeAssistant, entry: LocalHealthConfigEntry) -> None:
    """A device added, changed or removed: start again with the new set."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_remove_entry(hass: HomeAssistant, entry: LocalHealthConfigEntry) -> None:
    """Take the panel away with the integration."""
    async_remove_panel(hass)


async def async_unload_entry(hass: HomeAssistant, entry: LocalHealthConfigEntry) -> bool:
    """Stop devices and collection, close the store."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    # A reload keeps the panel, so a page open on it stays there.
    if entry.disabled_by:
        async_remove_panel(hass)
    for device in entry.runtime_data.devices.values():
        await device.async_unload()
    entry.runtime_data.collector.async_stop()
    await async_wait_import(hass)
    await hass.async_add_executor_job(entry.runtime_data.store.close)
    return True
