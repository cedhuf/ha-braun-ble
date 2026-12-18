"""Buttons to attribute or drop the oldest pending measurement of a device, or sync it now."""

from __future__ import annotations

from typing import Any

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import LocalHealthConfigEntry
from .const import DOMAIN
from .devices.device import Device


async def async_setup_entry(
    hass: HomeAssistant, entry: LocalHealthConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    for subentry_id, device in entry.runtime_data.devices.items():
        buttons: list[ButtonEntity] = [AssignButton(device, None)]
        buttons += [AssignButton(device, person) for person in device.people]
        if device.profile.wake_adverts:
            buttons.append(SyncButton(device))
        async_add_entities(buttons, config_subentry_id=subentry_id)


class SyncButton(CoordinatorEntity[Device], ButtonEntity):
    """Connect now, for devices reachable while asleep."""

    _attr_has_entity_name = True
    _attr_translation_key = "sync"

    def __init__(self, device: Device) -> None:
        super().__init__(device)
        self._attr_device_info = device.device_info
        self._attr_unique_id = f"{device.address}_sync"

    async def async_press(self) -> None:
        await self.coordinator.async_sync_device()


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

    async def async_press(self) -> None:
        if not self.coordinator.pending:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_pending")
        await self.coordinator.async_assign(None, self._person_id)
