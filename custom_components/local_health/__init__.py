"""Local Health: permanent local storage of health measurements."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import DATABASE
from .core.store import Store
from .panel import async_register_panel, async_remove_panel

type LocalHealthConfigEntry = ConfigEntry[Store]


async def async_setup_entry(hass: HomeAssistant, entry: LocalHealthConfigEntry) -> bool:
    """Open the measurement store."""
    entry.runtime_data = await hass.async_add_executor_job(Store, hass.config.path(DATABASE))
    await async_register_panel(hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: LocalHealthConfigEntry) -> bool:
    """Remove the panel and close the measurement store."""
    async_remove_panel(hass)
    await hass.async_add_executor_job(entry.runtime_data.close)
    return True
