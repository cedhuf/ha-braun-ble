"""What the panel shows about devices: the paired ones and supported ones in range."""

from __future__ import annotations

from typing import Any

from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant, callback

from .const import CONF_DISABLED, CONF_MODEL, CONF_PEOPLE, SUBENTRY_DEVICE
from .devices import PROFILES, profile_for_advertisement


@callback
def async_devices(hass: HomeAssistant, entry: Any, names: dict[str, str]) -> dict[str, Any]:
    paired = []
    for subentry in entry.get_subentries_of_type(SUBENTRY_DEVICE):
        device = entry.runtime_data.devices.get(subentry.subentry_id)
        paired.append(
            {
                "subentry_id": subentry.subentry_id,
                "title": subentry.title,
                "address": subentry.unique_id,
                "model": PROFILES[subentry.data[CONF_MODEL]].name,
                "disabled": bool(subentry.data.get(CONF_DISABLED)),
                "people": [
                    {"id": p["person_id"], "name": names.get(p["person_id"], "?")}
                    for p in subentry.data.get(CONF_PEOPLE, [])
                ],
                "last_synced": device.data["last_synced"] if device else None,
                "battery": device.data.get("battery") if device else None,
                "pending": device.async_pending() if device else [],
            }
        )
    known = {d["address"] for d in paired}
    nearby = {}
    for info in bluetooth.async_discovered_service_info(hass, connectable=False):
        if info.address not in known and (
            profile := profile_for_advertisement(info.name, info.service_uuids)
        ):
            nearby[info.address] = {
                "address": info.address,
                "name": info.name or profile.name,
                "model": profile.name,
            }
    return {
        "entry_id": entry.entry_id,
        "paired": paired,
        "nearby": list(nearby.values()),
        "supported": sorted(p.name for p in PROFILES.values()),
    }
