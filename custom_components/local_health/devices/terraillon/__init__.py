"""Terraillon models: the Color Connect scale, made by ICOMON."""

from __future__ import annotations

from ..kinds import BODY
from ..profile import DeviceProfile
from .protocols import icomon

PROFILES = (
    DeviceProfile(
        model_id="FI2319LB-C",
        manufacturer="Terraillon",
        name="Terraillon Color Connect",
        ble_name_prefixes=("COLOR CONNECT",),
        service_uuid=icomon.SERVICE_UUID,
        run_session=icomon.async_run_session,
        kind=BODY,
        user_slots=icomon.MAX_USERS,
        # shortcut: guessed from the Mac (asleep 0-8, awake 12-80 adverts in 5 s); set from the proxies' logs
        wake_adverts=10,
    ),
)
