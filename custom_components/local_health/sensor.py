"""Sensors of paired devices: last reading, per-person values, pending measurement."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import RestoreSensor, SensorEntity, SensorEntityDescription
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import LocalHealthConfigEntry
from .devices.device import Device
from .devices.kinds import DeviceSensorDescription
from .devices.messages import text


async def async_setup_entry(
    hass: HomeAssistant, entry: LocalHealthConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    for subentry_id, device in entry.runtime_data.devices.items():
        kind = device.profile.kind
        async_add_entities(
            [DeviceSensor(device, d) for d in (*kind.device_sensors, *device.profile.common_sensors)]
            + [PendingSensor(device)]
            + [PersonSensor(device, person, d) for person in device.people for d in kind.person_sensors],
            config_subentry_id=subentry_id,
        )


class DeviceSensor(CoordinatorEntity[Device], RestoreSensor):
    """One key of the device data."""

    _attr_has_entity_name = True

    def __init__(self, device: Device, description: SensorEntityDescription) -> None:
        super().__init__(device)
        self.entity_description = description
        self._attr_unique_id = f"{device.address}_{description.key}"
        self._attr_device_info = device.device_info

    async def async_added_to_hass(self) -> None:
        """Show the last known value until the device next connects."""
        await super().async_added_to_hass()
        key = self.entity_description.key
        if self.coordinator.data.get(key) is None and (last := await self.async_get_last_sensor_data()):
            self.coordinator.data[key] = last.native_value

    @property
    def native_value(self) -> float | int | str | None:
        return self.coordinator.data.get(self.entity_description.key)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """The latest record's details, for sensors that ask for them."""
        description = self.entity_description
        if not (isinstance(description, DeviceSensorDescription) and description.record_attributes):
            return None
        rec = self.coordinator.data.get("latest_record") or {}
        return {
            "measured_at": rec.get("timestamp"),
            **{key: rec.get(key) for key in self.coordinator.profile.kind.attributes},
            "sequence": rec.get("sequence"),
            "last_synced": self.coordinator.data.get("last_synced"),
            "raw_hex": rec.get("raw_hex"),
        }


class PersonSensor(CoordinatorEntity[Device], RestoreSensor):
    """Latest value attributed to one person, kept across restarts."""

    _attr_has_entity_name = True

    def __init__(self, device: Device, person: dict[str, Any], description: SensorEntityDescription) -> None:
        super().__init__(device)
        self.entity_description = description
        self._person_id = person["person_id"]
        self._attr_unique_id = f"{device.address}_{person['person_id']}_{description.key}"
        self._attr_translation_key = f"person_{description.key}"
        self._attr_translation_placeholders = {"person": person["name"]}
        self._attr_device_info = device.device_info
        self._attr_extra_state_attributes = {"measured_at": None}

    async def async_added_to_hass(self) -> None:
        """Restore the last attributed measurement."""
        await super().async_added_to_hass()
        if (data := await self.async_get_last_sensor_data()) and (state := await self.async_get_last_state()):
            self._attr_native_value = data.native_value
            self._attr_extra_state_attributes = {
                key: state.attributes.get(key)
                for key in ("measured_at", *self.coordinator.profile.kind.attributes)
            }

    @callback
    def _handle_coordinator_update(self) -> None:
        """Take the person's record if it is newer than the one shown."""
        record = self.coordinator.data["persons"].get(self._person_id)
        shown = self._attr_extra_state_attributes["measured_at"]
        if (
            record
            and record.get(self.entity_description.key) is not None
            and (shown is None or record["timestamp"] >= shown)
        ):
            self._attr_native_value = record[self.entity_description.key]
            self._attr_extra_state_attributes = {
                "measured_at": record["timestamp"],
                **{key: record.get(key) for key in self.coordinator.profile.kind.attributes},
            }
        super()._handle_coordinator_update()


class PendingSensor(CoordinatorEntity[Device], SensorEntity):
    """Oldest measurement still waiting to be attributed, as text with its time."""

    _attr_has_entity_name = True
    _attr_translation_key = "pending"

    def __init__(self, device: Device) -> None:
        super().__init__(device)
        self._attr_unique_id = f"{device.address}_pending"
        self._attr_device_info = device.device_info

    @property
    def native_value(self) -> str:
        if not self.coordinator.pending:
            return text(self.hass, "no_pending")
        return text(self.hass, "pending_value", self.coordinator.pending[0])

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        oldest = self.coordinator.pending[0] if self.coordinator.pending else {}
        kind = self.coordinator.profile.kind
        return {
            **{key: oldest.get(key) for key in kind.value_fields},
            "measured_at": oldest.get("timestamp"),
            **{key: oldest.get(key) for key in kind.attributes},
            "waiting": len(self.coordinator.pending),
        }
