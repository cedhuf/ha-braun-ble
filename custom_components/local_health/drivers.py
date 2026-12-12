"""Devices Local Health talks to directly, and whether one is in range."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant, callback

# Same matchers as the bluetooth section of the ha_braun_ble manifest.
DRIVERS = [
    {
        "id": "braun",
        "name": "Braun",
        "models": ["ThermoScan 7", "ThermoScan 4", "BUA6000"],
        "metrics": ["body_temperature", "blood_pressure_systolic", "blood_pressure_diastolic", "pulse"],
        "legacy_domain": "ha_braun_ble",
        "local_names": ("TS7", "TS4", "BUA"),
        "service_uuids": {"aeb23580-80b6-432d-9b5a-57ff6feea94e", "56484aae-a8eb-4a97-ac19-a8ea6373e05a"},
    }
]


@callback
def async_drivers(hass: HomeAssistant) -> list[dict[str, Any]]:
    seen = []
    if "bluetooth" in hass.config.components:
        from homeassistant.components import bluetooth  # noqa: PLC0415

        seen = bluetooth.async_discovered_service_info(hass, connectable=False)
    return [
        {
            "id": driver["id"],
            "name": driver["name"],
            "models": driver["models"],
            "metrics": driver["metrics"],
            # shortcut: the driver still lives in ha_braun_ble; set ready once it moves here.
            "ready": False,
            "legacy": bool(hass.config_entries.async_entries(driver["legacy_domain"])),
            "nearby": sorted(
                {
                    info.name
                    for info in seen
                    if (info.name or "").startswith(driver["local_names"])
                    or driver["service_uuids"] & set(info.service_uuids)
                }
            ),
        }
        for driver in DRIVERS
    ]
