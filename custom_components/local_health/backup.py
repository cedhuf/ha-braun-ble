"""Backup hooks: the database file is complete and still while HA copies it."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant

from .const import DOMAIN


def _stores(hass: HomeAssistant):
    return [
        entry.runtime_data.store
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.state is ConfigEntryState.LOADED
    ]


async def async_pre_backup(hass: HomeAssistant) -> None:
    for store in _stores(hass):
        await hass.async_add_executor_job(store.pause)


async def async_post_backup(hass: HomeAssistant) -> None:
    for store in _stores(hass):
        store.resume()
