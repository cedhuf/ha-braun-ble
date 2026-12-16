"""Sidebar panel: serves the frontend bundle and the websocket API it reads."""

from __future__ import annotations

from datetime import timedelta
import json
from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.loader import Integration, async_get_integrations
from homeassistant.helpers.dispatcher import async_dispatcher_connect, async_dispatcher_send
from homeassistant.util import dt as dt_util

from .const import CONF_DEFAULT_PERSON, CONF_DISABLED, CONF_PEOPLE, DOMAIN, SIGNAL_UPDATED, SUBENTRY_DEVICE
from .core.model import METRICS
from .devices import PROFILES
from .core.sources import KINDS
from .core.store import to_ms
from .core.series import HOUR_MS
from .drivers import async_devices
from .transfer import IMPORTERS, ExportView, ImportView, RestoreView, import_running, ws_import_subscribe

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
        for command in (
            ws_overview,
            ws_sources,
            ws_devices,
            ws_series,
            ws_assign,
            ws_enable,
            ws_link,
            ws_unlink,
            ws_onboarded,
            ws_subscribe,
            ws_import_subscribe,
            ws_metric,
            ws_readings,
            ws_hours,
            ws_delete_readings,
            ws_delete_hour,
            ws_sleep,
            ws_day,
            ws_recent,
            ws_trends,
            ws_delete_source,
            ws_dismiss,
            ws_priority,
            ws_set_order,
            ws_set_kind,
            ws_data,
            ws_compress,
            ws_delete_data,
            ws_person_add,
            ws_person_update,
        ):
            websocket_api.async_register_command(hass, command)
        hass.http.register_view(ImportView())
        hass.http.register_view(ExportView())
        hass.http.register_view(RestoreView())
        hass.data[f"{DOMAIN}_http"] = True
    if PANEL_PATH in hass.data.get(frontend.DATA_PANELS, {}):
        return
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
        # The toolbar pads for the status bar itself, as HA's own pages do.
        handle_safe_area=True,
    )


def async_remove_panel(hass: HomeAssistant) -> None:
    frontend.async_remove_panel(hass, PANEL_PATH, warn_if_unknown=False)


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
    persons, latest, onboarded, imported, dismissed = await hass.async_add_executor_job(
        lambda: (
            store.persons(),
            store.latest(),
            store.setting("onboarded") == "1",
            {kind: store.setting(f"import_{kind}") for kind in IMPORTERS},
            store.setting("dismissed_entities"),
        )
    )
    connection.send_result(
        msg["id"],
        {
            "persons": persons,
            "latest": latest,
            "onboarded": onboarded,
            "imports": {kind: json.loads(value) if value else None for kind, value in imported.items()},
            "dismissed": json.loads(dismissed) if dismissed else [],
            "names": await _source_names(hass),
        },
    )


async def _source_names(hass: HomeAssistant) -> dict[str, str]:
    """Readable names of the origins without a path: HA integrations, and Local Health's drivers."""
    domains = {e.domain for e in hass.config_entries.async_entries()}
    integrations = await async_get_integrations(hass, domains)
    names = {d: i.name for d, i in integrations.items() if isinstance(i, Integration)}
    return names | {p.manufacturer.lower(): p.manufacturer for p in PROFILES.values()}


@websocket_api.websocket_command(
    {
        vol.Required("type"): "local_health/series",
        vol.Required("person_id"): str,
        vol.Required("metrics"): [vol.In(METRICS)],
        vol.Optional("days"): vol.All(int, vol.Range(min=1)),
    }
)
@websocket_api.async_response
async def ws_series(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Every reading of some metrics for one person, over the last days or all time."""
    if (data := _data(hass, connection, msg)) is None:
        return
    since = dt_util.utcnow() - timedelta(days=msg["days"]) if "days" in msg else None
    store = data.store

    def read() -> dict[str, list[list[float]]]:
        points = store.points(msg["person_id"], msg["metrics"], since)
        # Dense series as means: hourly up to a month, daily beyond.
        bucket = HOUR_MS if msg.get("days", 9999) <= 31 else 24 * HOUR_MS
        for metric in msg["metrics"]:
            if means := store.dense_means(msg["person_id"], metric, since, bucket):
                points[metric] = sorted(points.get(metric, []) + means)
        return points

    connection.send_result(msg["id"], await hass.async_add_executor_job(read))


@websocket_api.websocket_command({vol.Required("type"): "local_health/devices"})
@websocket_api.async_response
async def ws_devices(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Paired devices with their pending measurements, and supported devices in range."""
    if (data := _data(hass, connection, msg)) is None:
        return
    entry = next(e for e in hass.config_entries.async_loaded_entries(DOMAIN))
    names = {p["id"]: p["name"] for p in await hass.async_add_executor_job(data.store.persons)}
    connection.send_result(msg["id"], async_devices(hass, entry, names))


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "local_health/assign",
        vol.Required("subentry_id"): str,
        vol.Required("record_id"): str,
        vol.Required("person_id"): vol.Any(str, None),
    }
)
@websocket_api.async_response
async def ws_assign(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Attribute a pending measurement to a person, or drop it with person_id null."""
    if (data := _data(hass, connection, msg)) is None:
        return
    if (device := data.devices.get(msg["subentry_id"])) is None:
        connection.send_error(msg["id"], "unknown_device", "No such device")
        return
    await device.async_assign(msg["record_id"], msg["person_id"])
    connection.send_result(msg["id"])


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "local_health/enable",
        vol.Required("subentry_id"): str,
        vol.Required("enabled"): bool,
    }
)
@callback
def ws_enable(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Turn a paired device on or off; off stops its Bluetooth sessions."""
    entry = next(iter(hass.config_entries.async_loaded_entries(DOMAIN)), None)
    subentry = entry and entry.subentries.get(msg["subentry_id"])
    if subentry is None:
        connection.send_error(msg["id"], "unknown_device", "No such device")
        return
    hass.config_entries.async_update_subentry(
        entry, subentry, data={**subentry.data, CONF_DISABLED: not msg["enabled"]}
    )
    connection.send_result(msg["id"])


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


_METRICS = vol.All([vol.In(METRICS)], vol.Length(min=1))


@websocket_api.websocket_command(
    {
        vol.Required("type"): "local_health/metric",
        vol.Required("person_id"): str,
        vol.Required("metrics"): _METRICS,
    }
)
@websocket_api.async_response
async def ws_metric(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Where one person's readings of a metric came from."""
    if (data := _data(hass, connection, msg)) is None:
        return
    origins = await hass.async_add_executor_job(data.store.origins, msg["person_id"], msg["metrics"])
    connection.send_result(msg["id"], {"origins": origins})


@websocket_api.websocket_command(
    {
        vol.Required("type"): "local_health/readings",
        vol.Required("person_id"): str,
        vol.Required("metrics"): _METRICS,
        vol.Optional("before"): int,
        vol.Optional("limit", default=100): vol.All(int, vol.Range(min=1, max=500)),
    }
)
@websocket_api.async_response
async def ws_readings(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """A page of one person's readings, newest first."""
    if (data := _data(hass, connection, msg)) is None:
        return
    rows = await hass.async_add_executor_job(
        data.store.readings, msg["person_id"], msg["metrics"], msg.get("before"), msg["limit"]
    )
    connection.send_result(msg["id"], rows)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "local_health/hours",
        vol.Required("person_id"): str,
        vol.Required("metric"): vol.In(METRICS),
        vol.Optional("before"): int,
        vol.Optional("limit", default=100): vol.All(int, vol.Range(min=1, max=500)),
    }
)
@websocket_api.async_response
async def ws_hours(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """A page of hourly summaries of a dense series, newest first."""
    if (data := _data(hass, connection, msg)) is None:
        return
    rows = await hass.async_add_executor_job(
        data.store.hours, msg["person_id"], msg["metric"], msg.get("before"), msg["limit"]
    )
    connection.send_result(msg["id"], rows)


@websocket_api.websocket_command(
    {vol.Required("type"): "local_health/readings/delete", vol.Required("ids"): [str]}
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_delete_readings(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Delete readings; each stays in the change log."""
    if (data := _data(hass, connection, msg)) is None:
        return
    store = data.store

    def delete() -> int:
        done = 0
        for measurement_id in msg["ids"]:
            try:
                store.delete_measurement(measurement_id)
                done += 1
            except KeyError:
                pass
        return done

    deleted = await hass.async_add_executor_job(delete)
    async_dispatcher_send(hass, SIGNAL_UPDATED)
    connection.send_result(msg["id"], {"deleted": deleted})


@websocket_api.websocket_command(
    {
        vol.Required("type"): "local_health/hours/delete",
        vol.Required("person_id"): str,
        vol.Required("metric"): vol.In(METRICS),
        vol.Required("hour"): int,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_delete_hour(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Delete one hour of a dense series; its samples stay in the change log."""
    if (data := _data(hass, connection, msg)) is None:
        return
    deleted = await hass.async_add_executor_job(
        data.store.delete_hour, msg["person_id"], msg["metric"], msg["hour"]
    )
    async_dispatcher_send(hass, SIGNAL_UPDATED)
    connection.send_result(msg["id"], {"deleted": deleted})


@websocket_api.websocket_command(
    {
        vol.Required("type"): "local_health/sleep",
        vol.Required("person_id"): str,
        vol.Optional("days", default=7): vol.All(int, vol.Range(min=1, max=3660)),
    }
)
@websocket_api.async_response
async def ws_sleep(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Sleep stages of one person's recent nights, newest first."""
    if (data := _data(hass, connection, msg)) is None:
        return
    since = (dt_util.now().date() - timedelta(days=msg["days"] - 1)).isoformat()
    nights = await hass.async_add_executor_job(data.store.sleep, msg["person_id"], since)
    connection.send_result(msg["id"], nights)


_DAILY = [
    "steps",
    "active_energy",
    "distance",
    "floors",
    "sleep_session",
    "sleep_score",
    "resting_heart_rate",
]


@websocket_api.websocket_command(
    {
        vol.Required("type"): "local_health/day",
        vol.Required("person_id"): str,
        vol.Required("date"): cv.date,
    }
)
@websocket_api.async_response
async def ws_day(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """One local day of a person: its readings, the mean of its dense series, its night's stages,
    heart rate by hour, and the mean of the daily values over the seven days before, to compare
    with."""
    if (data := _data(hass, connection, msg)) is None:
        return
    store, person_id, date = data.store, msg["person_id"], msg["date"]
    start = dt_util.start_of_local_day(date)
    end = dt_util.start_of_local_day(date + timedelta(days=1))

    def read() -> dict[str, Any]:
        night = date.isoformat()
        night = next((n for n in store.sleep(person_id, night) if n["night"] == night), None)
        # 25: the day clocks go back is one hour longer.
        hours = store.hours(person_id, "heart_rate", to_ms(end), 25)
        return {
            "readings": store.day(person_id, start, end),
            "dense": store.dense_day(person_id, start, end),
            "night": night,
            "hours": [h for h in reversed(hours) if h["hour"] >= to_ms(start)],
            "steps": store.counted_hours(person_id, "steps", start, end),
            "means": store.means(person_id, _DAILY, start - timedelta(days=7), start),
        }

    connection.send_result(msg["id"], await hass.async_add_executor_job(read))


@websocket_api.websocket_command(
    {vol.Required("type"): "local_health/trends", vol.Required("person_id"): str}
)
@websocket_api.async_response
async def ws_trends(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """The metrics of a person whose last measurements left their usual level, with the score."""
    if (data := _data(hass, connection, msg)) is None:
        return
    found = await hass.async_add_executor_job(data.store.trends, msg["person_id"], dt_util.utcnow())
    connection.send_result(msg["id"], found)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "local_health/recent",
        vol.Optional("limit", default=20): vol.All(int, vol.Range(min=1, max=100)),
    }
)
@websocket_api.async_response
async def ws_recent(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """The household's latest readings."""
    if (data := _data(hass, connection, msg)) is None:
        return
    connection.send_result(msg["id"], await hass.async_add_executor_job(data.store.recent, msg["limit"]))


@websocket_api.websocket_command(
    {vol.Required("type"): "local_health/offers/dismiss", vol.Required("entity_ids"): [str]}
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_dismiss(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Stop offering some entities on the home page."""
    if (data := _data(hass, connection, msg)) is None:
        return
    store = data.store

    def dismiss() -> None:
        known = json.loads(store.setting("dismissed_entities") or "[]")
        store.set_setting("dismissed_entities", json.dumps(sorted({*known, *msg["entity_ids"]})))

    await hass.async_add_executor_job(dismiss)
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): "local_health/priority",
        vol.Required("person_id"): str,
        vol.Optional("metric"): vol.In(METRICS),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_priority(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """A person's metrics that several families measured, ranked, and the order; with a metric,
    that metric's families with what they measured alone and together."""
    if (data := _data(hass, connection, msg)) is None:
        return
    store, person_id = data.store, msg["person_id"]
    if metric := msg.get("metric"):
        found = await hass.async_add_executor_job(store.conflicts, person_id, metric)
        connection.send_result(msg["id"], found[0] if found else None)
        return
    metrics, order = await hass.async_add_executor_job(
        lambda: (store.ranked_sources(person_id), store.order(person_id))
    )
    connection.send_result(msg["id"], {"metrics": metrics, "order": order})


@websocket_api.websocket_command(
    {
        vol.Required("type"): "local_health/priority/delete",
        vol.Required("person_id"): str,
        vol.Required("metric"): vol.In(METRICS),
        vol.Required("origins"): vol.All([str], vol.Length(min=1)),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_delete_source(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Delete what some origins recorded of one metric of a person."""
    if (data := _data(hass, connection, msg)) is None:
        return
    if import_running(hass):
        connection.send_error(msg["id"], "import_running", "An import is running")
        return
    deleted = await hass.async_add_executor_job(
        data.store.delete_source, msg["person_id"], msg["metric"], msg["origins"]
    )
    async_dispatcher_send(hass, SIGNAL_UPDATED)
    connection.send_result(msg["id"], deleted)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "local_health/priority/set",
        vol.Required("person_id"): str,
        vol.Required("order"): {str: [str]},
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_set_order(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Change which sources count for a person; the day counters' history is counted again."""
    if (data := _data(hass, connection, msg)) is None:
        return
    await hass.async_add_executor_job(data.store.set_order, msg["person_id"], msg["order"])
    async_dispatcher_send(hass, SIGNAL_UPDATED)
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): "local_health/sources/kind",
        vol.Required("family"): str,
        vol.Required("origins"): [str],
        vol.Required("kind"): vol.In(KINDS),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_set_kind(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Say what a source is, a device, a phone or an app, when its default is wrong."""
    if (data := _data(hass, connection, msg)) is None:
        return
    origins = dict.fromkeys(msg["origins"], msg["family"])
    await hass.async_add_executor_job(data.store.set_kind, origins, msg["kind"])
    async_dispatcher_send(hass, SIGNAL_UPDATED)
    connection.send_result(msg["id"])


@websocket_api.websocket_command({vol.Required("type"): "local_health/data"})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_data(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """How big the store is, and what holds the space."""
    if (data := _data(hass, connection, msg)) is None:
        return
    connection.send_result(msg["id"], await hass.async_add_executor_job(data.store.usage))


@websocket_api.websocket_command(
    {
        vol.Required("type"): "local_health/data/compress",
        vol.Required("months"): vol.All(int, vol.Range(min=1)),
        vol.Optional("apply", default=False): bool,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_compress(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Keep only hourly summaries before the last months: what it frees, or do it."""
    if (data := _data(hass, connection, msg)) is None:
        return
    before = dt_util.now() - timedelta(days=round(msg["months"] * 30.44))
    freed = await hass.async_add_executor_job(data.store.compress, before, msg["apply"])
    if msg["apply"]:
        await hass.async_add_executor_job(data.store.vacuum)
        async_dispatcher_send(hass, SIGNAL_UPDATED)
    connection.send_result(msg["id"], freed)


@websocket_api.websocket_command(
    {vol.Required("type"): "local_health/data/delete", vol.Optional("person_id"): str}
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_delete_data(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Delete one person and all their data, or, without a person, everything; devices drop them."""
    if (data := _data(hass, connection, msg)) is None:
        return
    if import_running(hass):
        connection.send_error(msg["id"], "import_running", "An import is running")
        return
    store = data.store
    person_id = msg.get("person_id")
    entry = next(e for e in hass.config_entries.async_entries(DOMAIN) if e.runtime_data is data)
    for subentry in entry.get_subentries_of_type(SUBENTRY_DEVICE):
        people = [p for p in subentry.data.get(CONF_PEOPLE, []) if person_id not in (None, p["person_id"])]
        default = subentry.data.get(CONF_DEFAULT_PERSON)
        hass.config_entries.async_update_subentry(
            entry,
            subentry,
            data={
                **subentry.data,
                CONF_PEOPLE: people,
                CONF_DEFAULT_PERSON: None if person_id in (None, default) else default,
            },
        )
    if person_id:
        await hass.async_add_executor_job(store.delete_person, person_id)
    else:
        await hass.async_add_executor_job(store.delete_all)
    await hass.async_add_executor_job(store.vacuum)
    # The collector and the sensors hold the links and persons: start them again from the store.
    hass.config_entries.async_schedule_reload(entry.entry_id)
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): "local_health/person/add",
        vol.Exclusive("ha_person", "who"): str,
        vol.Exclusive("name", "who"): vol.All(str, vol.Length(min=1)),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_person_add(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Follow an HA person, or add a guest without an HA account; returns the person id."""
    if (data := _data(hass, connection, msg)) is None:
        return
    if ha_person := msg.get("ha_person"):
        if (state := hass.states.get(ha_person)) is None or state.domain != "person":
            connection.send_error(msg["id"], "unknown_person", f"{ha_person} is not a person")
            return
        name = state.attributes.get("friendly_name", ha_person)
        person_id = await hass.async_add_executor_job(data.store.person_for_ha, ha_person, name)
    elif name := msg.get("name", "").strip():
        person_id = await hass.async_add_executor_job(data.store.add_person, name)
    else:
        connection.send_error(msg["id"], "invalid", "ha_person or name is required")
        return
    async_dispatcher_send(hass, SIGNAL_UPDATED)
    connection.send_result(msg["id"], {"person_id": person_id})


@websocket_api.websocket_command(
    {
        vol.Required("type"): "local_health/person/update",
        vol.Required("person_id"): str,
        vol.Optional("name"): vol.All(str, vol.Length(min=1)),
        vol.Optional("ha_person"): vol.Any(str, None),
        vol.Optional("height"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=50, max=250))),
        vol.Optional("birth_date"): vol.Any(None, cv.date),
        vol.Optional("sex"): vol.Any(None, vol.In(["female", "male"])),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_person_update(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Rename a guest, link or unlink an HA person, or set the body profile."""
    if (data := _data(hass, connection, msg)) is None:
        return
    store = data.store
    persons = {p["id"]: p for p in await hass.async_add_executor_job(store.persons)}
    if (person := persons.get(msg["person_id"])) is None:
        connection.send_error(msg["id"], "unknown_person", "No such person")
        return
    if "ha_person" in msg and msg["ha_person"] != person["ha_person"]:
        if any(p["ha_person"] == msg["ha_person"] for p in persons.values() if msg["ha_person"]):
            connection.send_error(msg["id"], "already_followed", msg["ha_person"])
            return
        await hass.async_add_executor_job(store.link_person, person["id"], msg["ha_person"])
    if "name" in msg:
        await hass.async_add_executor_job(store.rename_person, person["id"], msg["name"].strip())
    if {"height", "birth_date", "sex"} & msg.keys():
        birth = msg["birth_date"].isoformat() if msg.get("birth_date") else None
        await hass.async_add_executor_job(
            store.set_body,
            person["id"],
            msg.get("height", person["height"]),
            birth if "birth_date" in msg else person["birth_date"],
            msg.get("sex", person["sex"]),
        )
    if "name" in msg or "ha_person" in msg:
        # Devices name their per-person sensors and buttons when they load.
        entry = next(e for e in hass.config_entries.async_entries(DOMAIN) if e.runtime_data is data)
        hass.config_entries.async_schedule_reload(entry.entry_id)
    async_dispatcher_send(hass, SIGNAL_UPDATED)
    connection.send_result(msg["id"])
