"""Braun models: ThermoScan thermometers and ExactFit blood pressure monitors."""

from __future__ import annotations

from ..kinds import BLOOD_PRESSURE, TEMPERATURE
from ..profile import DeviceProfile, PinPairing
from .protocols import exactfit, thermoscan

THERMOSCAN_PAIRING = PinPairing(thermoscan.async_request_pin, thermoscan.keys_from_pin)

PROFILES = (
    DeviceProfile(
        model_id="IRT6575",
        manufacturer="Braun",
        name="Braun ThermoScan 7+ Connect",
        ble_name_prefixes=("TS7", "IRT6575", "ThermoScan 7"),
        service_uuid=thermoscan.RECORD_SERVICE_UUID,
        run_session=thermoscan.async_run_session,
        kind=TEMPERATURE,
        pairing=THERMOSCAN_PAIRING,
    ),
    DeviceProfile(
        model_id="IRT3575",
        manufacturer="Braun",
        name="Braun ThermoScan 4 Connect",
        ble_name_prefixes=("TS4", "IRT3575", "ThermoScan 4"),
        service_uuid=thermoscan.RECORD_SERVICE_UUID,
        run_session=thermoscan.async_run_session,
        kind=TEMPERATURE,
        pairing=THERMOSCAN_PAIRING,
    ),
    DeviceProfile(
        model_id="BUA6350",
        manufacturer="Braun",
        name="Braun ExactFit 5 Connect",
        ble_name_prefixes=("BUA6350",),
        service_uuid=exactfit.MEASUREMENT_SERVICE_UUID,
        run_session=exactfit.async_run_session,
        kind=BLOOD_PRESSURE,
        device_users=exactfit.USERS,
        # The battery characteristic sends 0x82, not a percentage.
        has_battery=False,
    ),
)
