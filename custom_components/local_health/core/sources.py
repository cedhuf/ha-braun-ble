"""What measured a reading: its family (one kind of device, across renames and models) and kind.

An origin is the path a reading came by, then the writer the path names, then the writer's
device model when the path describes it: `withings`, `apple_health/Withings`,
`apple_health/Withings/Withings Scale`. Families and kinds here are defaults; the user's
corrections are stored with the origins and win.
"""

from __future__ import annotations

import re

DEVICE, PHONE, APP = "device", "phone", "app"
KINDS = (DEVICE, PHONE, APP)

# Device models that are phones, as Apple Health and Health Connect name them.
PHONES = {"iPhone", "Phone"}
# HA integrations that report the phone's own sensors.
PHONE_PLATFORMS = {"mobile_app"}
# Writers that name no device model but are a device's own app.
DEVICE_APPS = {"Braun Family Care", "Fossil Hybrid", "iHealth", "Omron Connect", "Garmin Connect"}

_FIELD = re.compile(r"(\w+):([^,>]*)")


def apple_device(text: str | None) -> tuple[str, str] | None:
    """(manufacturer, model) of an Apple Health record's `device` description, if it has a model."""
    if not text:
        return None
    fields = {key: value.strip() for key, value in _FIELD.findall(text)}
    model = fields.get("model", "")
    # Accessories such as headphones carry a hexadecimal product id instead of a model.
    if not model or model.startswith("0x"):
        return None
    if " via " in fields.get("name", ""):
        # A device the writing app relayed or computed from, not one that measured.
        return fields.get("manufacturer", ""), f"{model} ({fields['name']})"
    return fields.get("manufacturer", ""), model


def family_of(manufacturer: str, model: str) -> str:
    """A readable family name: "Apple Watch", "Google Fitbit Air", "Withings Scale"."""
    maker = manufacturer.removesuffix(" Inc.").removesuffix(" Inc").strip()
    # Fitness machines are named by a reverse-DNS id: "com.apple.health.fitnessmachinemodel.treadmill".
    model = model.rsplit(".", 1)[-1] if model.count(".") > 2 else model
    if not maker or model.lower().startswith(maker.lower()):
        return model
    return f"{maker} {model}"


def kind_of_device(model: str) -> str:
    if model in PHONES:
        return PHONE
    return APP if " via " in model else DEVICE


def default(origin: str) -> tuple[str, str]:
    """(family, kind) of an origin nobody described: integrations and drivers are devices,
    an app's writer without a model is an app unless it is a known device's app."""
    parts = origin.split("/", 2)
    if parts[0].endswith("_legacy"):
        # Readings set apart until an import replaces them: never another origin's copy.
        return origin, APP
    if len(parts) == 1:
        return origin, PHONE if origin in PHONE_PLATFORMS else DEVICE
    if len(parts) == 3:
        return parts[2], kind_of_device(parts[2])
    return parts[1], DEVICE if parts[1] in DEVICE_APPS else APP


def resolve(path: str, writers: dict[str, dict[str, str]]) -> dict[str, tuple[str, str]]:
    """Families and kinds of one import's origins. writers: writer name: {model: manufacturer},
    with "" for records that name no model. A writer whose records name one family only gives
    it to its records without a model too."""
    found = {}
    for writer, models in writers.items():
        families = {}
        for model, manufacturer in models.items():
            if model:
                family = family_of(manufacturer, model)
                families[family] = kind_of_device(model)
                found[f"{path}/{writer}/{model}"] = (family, families[family])
        if "" in models:
            if len(families) == 1:
                found[f"{path}/{writer}"] = next(iter(families.items()))
            else:
                found[f"{path}/{writer}"] = default(f"{path}/{writer}")
    return found
