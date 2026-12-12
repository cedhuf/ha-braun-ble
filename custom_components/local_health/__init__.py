"""Local Health: permanent local storage of health measurements."""

from __future__ import annotations

from dataclasses import dataclass, field

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import config_validation as cv

from .collector import Collector
from .const import CONF_DISABLED, DATABASE, DOMAIN, SUBENTRY_DEVICE
from .core.store import Store
from .devices.device import Device
from .migrate import async_import_legacy, async_merge_import_duplicates
from .panel import async_register_panel, async_remove_panel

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
    store = await hass.async_add_executor_job(Store, hass.config.path(DATABASE))
    entry.runtime_data = LocalHealthData(store, Collector(hass, store))
    imported = await async_import_legacy(hass, entry, store)
    await async_merge_import_duplicates(hass, entry, store)

    names = {p["id"]: p["name"] for p in await hass.async_add_executor_job(store.persons)}
    for subentry in entry.get_subentries_of_type(SUBENTRY_DEVICE):
        if subentry.data.get(CONF_DISABLED):
            continue
        device = Device(hass, entry, subentry, store, names)
        await device.async_setup()
        if kept := imported.get(subentry.subentry_id):
            await device.async_import(kept["pending"], kept["latest"], kept["last_synced"])
        entry.runtime_data.devices[subentry.subentry_id] = device

    await entry.runtime_data.collector.async_start()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    await async_register_panel(hass)
    return True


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
    await hass.async_add_executor_job(entry.runtime_data.store.close)
    return True
