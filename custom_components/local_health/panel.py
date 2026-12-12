"""Sidebar panel: serves the frontend bundle and the websocket API it reads."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect, async_dispatcher_send

from .const import DOMAIN, SIGNAL_UPDATED
from .drivers import async_drivers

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
        for command in (ws_overview, ws_sources, ws_drivers, ws_link, ws_unlink, ws_onboarded, ws_subscribe):
            websocket_api.async_register_command(hass, command)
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


def _data(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]):
    entry = next(
        (e for e in hass.config_entries.async_entries(DOMAIN) if e.state is ConfigEntryState.LOADED), None
    )
    if entry is None:
        connection.send_error(msg["id"], "not_loaded", "Local Health is not loaded")
        return None
    return entry.runtime_data


@websocket_api.websocket_command({vol.Required("type"): "local_health/overview"})
@websocket_api.async_response
async def ws_overview(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Persons kept by Local Health and the latest reading of each of their metrics."""
    if (data := _data(hass, connection, msg)) is None:
        return
    store = data.store
    persons, latest, onboarded = await hass.async_add_executor_job(
        lambda: (store.persons(), store.latest(), store.setting("onboarded") == "1")
    )
    connection.send_result(msg["id"], {"persons": persons, "latest": latest, "onboarded": onboarded})


@websocket_api.websocket_command({vol.Required("type"): "local_health/drivers"})
@callback
def ws_drivers(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Devices Local Health drives itself, with those seen nearby."""
    connection.send_result(msg["id"], async_drivers(hass))


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "local_health/onboarded"})
@websocket_api.async_response
async def ws_onboarded(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Remember that the first-run screen was completed or skipped."""
    if (data := _data(hass, connection, msg)) is not None:
        await hass.async_add_executor_job(data.store.set_setting, "onboarded", "1")
        async_dispatcher_send(hass, SIGNAL_UPDATED)
        connection.send_result(msg["id"])


@websocket_api.websocket_command({vol.Required("type"): "local_health/sources"})
@websocket_api.async_response
async def ws_sources(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Health entities found in other integrations, grouped by config entry."""
    if (data := _data(hass, connection, msg)) is not None:
        connection.send_result(msg["id"], data.collector.async_sources())


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "local_health/link",
        vol.Required("entity_ids"): [str],
        vol.Required("ha_person"): str,
    }
)
@websocket_api.async_response
async def ws_link(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Link entities to an HA person and backfill what the recorder still holds."""
    if (data := _data(hass, connection, msg)) is None:
        return
    state = hass.states.get(msg["ha_person"])
    if state is None or state.domain != "person":
        connection.send_error(msg["id"], "unknown_person", f"{msg['ha_person']} is not a person")
        return
    person_id = await hass.async_add_executor_job(
        data.store.person_for_ha, msg["ha_person"], state.attributes.get("friendly_name", state.entity_id)
    )
    added = await data.collector.async_link(msg["entity_ids"], person_id)
    connection.send_result(msg["id"], {"added": added})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): "local_health/unlink", vol.Required("entity_ids"): [str]}
)
@websocket_api.async_response
async def ws_unlink(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Stop collecting entities; stored measurements stay."""
    if (data := _data(hass, connection, msg)) is not None:
        await data.collector.async_unlink(msg["entity_ids"])
        connection.send_result(msg["id"])


@websocket_api.websocket_command({vol.Required("type"): "local_health/subscribe"})
@callback
def ws_subscribe(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Tell the panel whenever stored data changes."""

    @callback
    def forward() -> None:
        connection.send_message(websocket_api.event_message(msg["id"], {}))

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(hass, SIGNAL_UPDATED, forward)
    connection.send_result(msg["id"])
