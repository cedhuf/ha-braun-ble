"""Buttons to attribute or drop the oldest pending measurement of a device."""

from __future__ import annotations

from typing import Any

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import LocalHealthConfigEntry
from .devices.device import Device


async def async_setup_entry(
    hass: HomeAssistant, entry: LocalHealthConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    for subentry_id, device in entry.runtime_data.devices.items():
        async_add_entities(
            [AssignButton(device, None)] + [AssignButton(device, person) for person in device.people],
            config_subentry_id=subentry_id,
        )


class AssignButton(CoordinatorEntity[Device], ButtonEntity):
    """Attribute the oldest pending measurement to a person, or drop it."""

    _attr_has_entity_name = True

    def __init__(self, device: Device, person: dict[str, Any] | None) -> None:
        super().__init__(device)
        self._attr_device_info = device.device_info
        if person is None:
            self._person_id = None
            self._attr_translation_key = "ignore"
            self._attr_unique_id = f"{device.address}_ignore"
        else:
            self._person_id = person["person_id"]
            self._attr_translation_key = "assign"
            self._attr_translation_placeholders = {"person": person["name"]}
            self._attr_unique_id = f"{device.address}_{person['person_id']}_assign"

    @property
    def available(self) -> bool:
        """Only usable while a measurement is waiting."""
        return super().available and bool(self.coordinator.pending)

    async def async_press(self) -> None:
        await self.coordinator.async_assign(None, self._person_id)
