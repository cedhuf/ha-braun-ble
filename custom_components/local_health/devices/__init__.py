"""Devices Local Health reads itself. Each manufacturer is a package listing its PROFILES."""

from __future__ import annotations

from . import braun, terraillon
from .profile import DeviceProfile

PROFILES: dict[str, DeviceProfile] = {p.model_id: p for p in (*braun.PROFILES, *terraillon.PROFILES)}


def _named(profile: DeviceProfile, name: str | None) -> bool:
    return bool(name) and any(p.lower() in name.lower() for p in profile.ble_name_prefixes)


def profile_for_advertisement(name: str | None, service_uuids: list[str]) -> DeviceProfile | None:
    """Recognise a model from its advertised service UUID or, failing that, its name."""
    for profile in PROFILES.values():
        # Models sharing a service UUID are told apart by name when it is advertised.
        if profile.service_uuid in service_uuids and _named(profile, name):
            return profile
    for profile in PROFILES.values():
        if profile.service_uuid in service_uuids or _named(profile, name):
            return profile
    return None
