"""Local Health: permanent local storage of health measurements."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .collector import Collector
from .const import DATABASE
from .core.store import Store
from .panel import async_register_panel, async_remove_panel


@dataclass
class LocalHealthData:
    store: Store
    collector: Collector


type LocalHealthConfigEntry = ConfigEntry[LocalHealthData]


async def async_setup_entry(hass: HomeAssistant, entry: LocalHealthConfigEntry) -> bool:
    """Open the store, start collecting linked entities and show the panel."""
    store = await hass.async_add_executor_job(Store, hass.config.path(DATABASE))
    collector = Collector(hass, store)
    entry.runtime_data = LocalHealthData(store, collector)
    await collector.async_start()
    await async_register_panel(hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: LocalHealthConfigEntry) -> bool:
    """Remove the panel, stop collecting and close the store."""
    async_remove_panel(hass)
    entry.runtime_data.collector.async_stop()
    await hass.async_add_executor_job(entry.runtime_data.store.close)
    return True
