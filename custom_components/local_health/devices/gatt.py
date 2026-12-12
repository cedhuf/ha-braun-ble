"""Standard GATT characteristics every device exposes."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from bleak import BleakClient

BATTERY_LEVEL_UUID = "00002a19-0000-1000-8000-00805f9b34fb"
MODEL_NUMBER_UUID = "00002a24-0000-1000-8000-00805f9b34fb"
FIRMWARE_REVISION_UUID = "00002a26-0000-1000-8000-00805f9b34fb"

if TYPE_CHECKING:
    from .device import Device

_LOGGER = logging.getLogger(__name__)


async def async_read_identity(device: Device, client: BleakClient) -> None:
    """Read the standard model number and firmware revision strings."""
    for key, uuid in (("model_number", MODEL_NUMBER_UUID), ("firmware", FIRMWARE_REVISION_UUID)):
        raw = bytes(await client.read_gatt_char(uuid))
        _LOGGER.debug("%s %s raw: %s", device.address, key, raw.hex())
        device.data[key] = raw.decode(errors="replace")
