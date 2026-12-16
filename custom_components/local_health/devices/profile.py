"""What a supported model declares: how it is recognised, reached and what it measures."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
import asyncio
from typing import TYPE_CHECKING

from bleak import BleakClient

from homeassistant.components.sensor import SensorEntityDescription

from .kinds import COMMON_SENSORS, MeasurementKind

if TYPE_CHECKING:
    from .device import Device

SessionRunner = Callable[["Device", BleakClient, asyncio.Event], Awaitable[None]]


@dataclass(frozen=True)
class PinPairing:
    """Pairing where the device shows a PIN that unlocks its keys."""

    # Puts a connected device into key recovery; returns what keys_from_pin needs.
    request: Callable[[BleakClient], Awaitable[tuple[bytes, bytes]]]
    # Returns the subentry data holding the keys, or None for a wrong PIN.
    keys_from_pin: Callable[[str, bytes, bytes], dict[str, str] | None]


@dataclass(frozen=True)
class DeviceProfile:
    """One supported model."""

    model_id: str
    manufacturer: str
    name: str
    ble_name_prefixes: tuple[str, ...]
    # Advertised service UUID used to recognise the model.
    service_uuid: str
    # Runs one connected session, handing records to the device until disconnected.
    run_session: SessionRunner
    kind: MeasurementKind
    pairing: PinPairing | None = None
    # Users selectable on the device itself, reported with each measurement.
    device_users: tuple[str, ...] = ()
    has_battery: bool = True
    # Users the device learns from Local Health (height, age, sex), numbered 1 to user_slots.
    user_slots: int = 0
    # Adverts in 5 s from one receiver that mean the device woke up; 0 connects on any advert.
    wake_adverts: int = 0

    @property
    def common_sensors(self) -> tuple[SensorEntityDescription, ...]:
        """Return the device sensors every model has, minus a battery it cannot report."""
        return tuple(d for d in COMMON_SENSORS if d.key != "battery" or self.has_battery)
