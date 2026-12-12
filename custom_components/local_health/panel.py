"""Sidebar panel: serves the frontend bundle and the websocket API it reads."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant

from .const import DOMAIN

URL_BASE = "/local_health_panel"
PANEL_PATH = "local-health"
BUNDLE = Path(__file__).parent / "frontend" / "local-health-panel.js"


async def async_register_panel(hass: HomeAssistant) -> None:
    """Register the static path and websocket commands once per HA run, then the panel."""
    if not hass.data.get(f"{DOMAIN}_http"):
        # aiohttp routes cannot be removed while HA runs, so they survive an entry reload.
        await hass.http.async_register_static_paths(
            [StaticPathConfig(URL_BASE, str(BUNDLE.parent), cache_headers=True)]
        )
        websocket_api.async_register_command(hass, ws_overview)
        hass.data[f"{DOMAIN}_http"] = True
    version = int((await hass.async_add_executor_job(BUNDLE.stat)).st_mtime)
    await panel_custom.async_register_panel(
        hass,
        webcomponent_name="local-health-panel",
        frontend_url_path=PANEL_PATH,
        module_url=f"{URL_BASE}/{BUNDLE.name}?v={version}",
        sidebar_title="Local Health",
        sidebar_icon="mdi:heart-pulse",
        require_admin=False,
        config={},
    )


def async_remove_panel(hass: HomeAssistant) -> None:
    frontend.async_remove_panel(hass, PANEL_PATH)


@websocket_api.websocket_command({vol.Required("type"): "local_health/overview"})
@websocket_api.async_response
async def ws_overview(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Persons kept by Local Health and the latest reading of each of their metrics."""
    entry = next(
        (e for e in hass.config_entries.async_entries(DOMAIN) if e.state is ConfigEntryState.LOADED), None
    )
    if entry is None:
        connection.send_error(msg["id"], "not_loaded", "Local Health is not loaded")
        return
    store = entry.runtime_data
    persons, latest = await hass.async_add_executor_job(lambda: (store.persons(), store.latest()))
    connection.send_result(msg["id"], {"persons": persons, "latest": latest})
