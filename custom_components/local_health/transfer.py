"""Imports from the panel, run in the background, and downloads of the data as a backup or as CSV."""

from __future__ import annotations

import json
import logging
import os
import tempfile
from typing import Any

from homeassistant.util import dt as dt_util

from aiohttp import web
import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.components.http import KEY_HASS, HomeAssistantView, require_admin
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.util import slugify
from homeassistant.helpers.dispatcher import (
    async_dispatcher_connect,
    async_dispatcher_send,
    dispatcher_send,
)

from .const import DATABASE, DOMAIN, SIGNAL_UPDATED
from .core.admin import check_backup
from .core.store import Store
from .importers import apple_health, google_takeout

# Format name: its importer, with load(store, path, person_id, progress, counts) -> skipped.
IMPORTERS = {apple_health.SOURCE: apple_health, google_takeout.SOURCE: google_takeout}

_LOGGER = logging.getLogger(__name__)
SIGNAL_IMPORT = f"{DOMAIN}_import"
_JOB = f"{DOMAIN}_import_job"
_TASK = f"{DOMAIN}_import_task"
_CHUNK = 1 << 20


def import_running(hass: HomeAssistant) -> bool:
    return hass.data.get(_JOB, {}).get("state") == "running"


async def async_wait_import(hass: HomeAssistant) -> None:
    """Let a running import finish: it writes through the store an unload is about to close."""
    if (task := hass.data.get(_TASK)) and not task.done():
        await task


def _store(hass: HomeAssistant) -> Store | None:
    entry = next(
        (e for e in hass.config_entries.async_entries(DOMAIN) if e.state is ConfigEntryState.LOADED), None
    )
    return entry.runtime_data.store if entry else None


class ImportView(HomeAssistantView):
    """POST /api/local_health/import?format=...&person_id=... (or ha_person=...): the raw zip as the
    request body."""

    url = "/api/local_health/import"
    name = "api:local_health:import"

    @require_admin
    async def post(self, request: web.Request) -> web.Response:
        hass = request.app[KEY_HASS]
        if (store := _store(hass)) is None:
            return self.json_message("Local Health is not loaded", 503)
        if import_running(hass):
            return self.json_message("An import is already running", 409)
        # Claimed before the upload, which takes a while: a second click is refused above.
        hass.data[_JOB] = {"state": "running", "progress": 0.0}
        try:
            return await self._start(hass, store, request)
        except BaseException:
            hass.data.pop(_JOB, None)
            raise

    async def _start(self, hass: HomeAssistant, store: Store, request: web.Request) -> web.Response:
        person_id = request.query.get("person_id", "")
        if (kind := request.query.get("format", apple_health.SOURCE)) not in IMPORTERS:
            hass.data.pop(_JOB, None)
            return self.json_message("Unknown format", 400)
        if (ha_person := request.query.get("ha_person")) and (state := hass.states.get(ha_person)):
            name = state.attributes.get("friendly_name", ha_person)
            person_id = await hass.async_add_executor_job(store.person_for_ha, ha_person, name)
        persons = await hass.async_add_executor_job(store.persons)
        if person_id not in {p["id"] for p in persons}:
            hass.data.pop(_JOB, None)
            return self.json_message("Unknown person", 400)

        handle = await hass.async_add_executor_job(
            lambda: tempfile.NamedTemporaryFile(prefix="local_health_", suffix=".zip", delete=False)
        )
        try:
            # Streamed to disk: an export can be hundreds of megabytes.
            async for chunk in request.content.iter_chunked(_CHUNK):
                await hass.async_add_executor_job(handle.write, chunk)
        except BaseException:
            await hass.async_add_executor_job(_discard, handle)
            raise
        await hass.async_add_executor_job(handle.close)
        # The entry may have reloaded during the upload: write through the store open now.
        if (store := _store(hass)) is None:
            await hass.async_add_executor_job(os.unlink, handle.name)
            hass.data.pop(_JOB, None)
            return self.json_message("Local Health is not loaded", 503)

        job: dict[str, Any] = {
            "state": "running",
            "progress": 0.0,
            "format": kind,
            "person_id": person_id,
            "counts": {},
        }
        hass.data[_JOB] = job
        async_dispatcher_send(hass, SIGNAL_IMPORT)
        hass.data[_TASK] = hass.async_create_background_task(
            _run(hass, store, handle.name, job), "local_health import"
        )
        return self.json({"started": True})


def _discard(handle: Any) -> None:
    handle.close()
    os.unlink(handle.name)


async def _run(hass: HomeAssistant, store: Store, path: str, job: dict[str, Any]) -> None:
    person_id = job["person_id"]
    counts: dict[str, int] = job["counts"]

    def progress(fraction: float) -> None:
        job["progress"] = round(fraction, 3)
        dispatcher_send(hass, SIGNAL_IMPORT)

    def work() -> None:
        job["skipped"] = IMPORTERS[job["format"]].load(store, path, person_id, progress, counts)

    try:
        await hass.async_add_executor_job(work)
        job["state"] = "done"
        summary = {
            "at": dt_util.utcnow().isoformat(),
            "person_id": person_id,
            "counts": counts,
            "skipped": job.get("skipped", {}),
        }
        await hass.async_add_executor_job(store.set_setting, f"import_{job['format']}", json.dumps(summary))
    except Exception as err:  # noqa: BLE001  the panel shows why; the log has the trace
        _LOGGER.exception("Import failed")
        job["state"], job["error"] = "failed", str(err)
    finally:
        await hass.async_add_executor_job(os.unlink, path)
        async_dispatcher_send(hass, SIGNAL_IMPORT)
        async_dispatcher_send(hass, SIGNAL_UPDATED)


@websocket_api.websocket_command({vol.Required("type"): "local_health/import/subscribe"})
@websocket_api.require_admin
@callback
def ws_import_subscribe(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """The current import, if any, then every change of it."""

    @callback
    def forward() -> None:
        connection.send_message(websocket_api.event_message(msg["id"], hass.data.get(_JOB)))

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(hass, SIGNAL_IMPORT, forward)
    connection.send_result(msg["id"])
    forward()


class ExportView(HomeAssistantView):
    """GET /api/local_health/export?format=sqlite|csv[&person_id=...]: a file download."""

    url = "/api/local_health/export"
    name = "api:local_health:export"

    @require_admin
    async def get(self, request: web.Request) -> web.StreamResponse:
        hass = request.app[KEY_HASS]
        if (store := _store(hass)) is None:
            return self.json_message("Local Health is not loaded", 503)
        kind = request.query.get("format")
        person_id = request.query.get("person_id") or None
        if kind not in ("sqlite", "csv"):
            return self.json_message("format must be sqlite or csv", 400)
        persons = {p["id"]: p["name"] for p in await hass.async_add_executor_job(store.persons)}
        if person_id and person_id not in persons:
            return self.json_message("Unknown person", 400)

        stamp = dt_util.now().strftime("%Y-%m-%d")
        who = f"-{slugify(persons[person_id])}" if person_id else ""
        name = f"local-health-{stamp}.db" if kind == "sqlite" else f"local-health{who}-{stamp}.zip"
        path = await hass.async_add_executor_job(_temp_path, name)
        try:
            if kind == "sqlite":
                await hass.async_add_executor_job(store.copy_to, path)
            else:
                await hass.async_add_executor_job(store.export_csv, path, person_id)
            size = await hass.async_add_executor_job(os.path.getsize, path)
            response = web.StreamResponse(
                headers={
                    "Content-Type": "application/octet-stream",
                    "Content-Disposition": f'attachment; filename="{name}"',
                    "Content-Length": str(size),
                }
            )
            await response.prepare(request)
            handle = await hass.async_add_executor_job(open, path, "rb")
            try:
                while chunk := await hass.async_add_executor_job(handle.read, _CHUNK):
                    await response.write(chunk)
            finally:
                await hass.async_add_executor_job(handle.close)
            await response.write_eof()
            return response
        finally:
            await hass.async_add_executor_job(os.unlink, path)


class RestoreView(HomeAssistantView):
    """POST /api/local_health/restore: a database downloaded from Local Health as the request body;
    checked, then put in place when Local Health reloads, the current one kept as health.db.bak."""

    url = "/api/local_health/restore"
    name = "api:local_health:restore"

    @require_admin
    async def post(self, request: web.Request) -> web.Response:
        hass = request.app[KEY_HASS]
        entry = next(
            (e for e in hass.config_entries.async_entries(DOMAIN) if e.state is ConfigEntryState.LOADED), None
        )
        if entry is None:
            return self.json_message("Local Health is not loaded", 503)
        if import_running(hass):
            return self.json_message("An import is running", 409)
        target = hass.config.path(DATABASE) + ".restore"
        part = target + ".part"
        handle = await hass.async_add_executor_job(open, part, "wb")
        try:
            async for chunk in request.content.iter_chunked(_CHUNK):
                await hass.async_add_executor_job(handle.write, chunk)
        finally:
            await hass.async_add_executor_job(handle.close)
        try:
            found = await hass.async_add_executor_job(check_backup, part)
        except ValueError as err:
            await hass.async_add_executor_job(os.unlink, part)
            return self.json_message(str(err), 400)
        await hass.async_add_executor_job(os.replace, part, target)
        hass.config_entries.async_schedule_reload(entry.entry_id)
        return self.json(found)


def _temp_path(name: str) -> str:
    handle, path = tempfile.mkstemp(prefix="local_health_", suffix=os.path.splitext(name)[1])
    os.close(handle)
    return path
