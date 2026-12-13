"""What measured a reading: its family (one kind of device, across renames and models) and kind.

An origin is the path a reading came by, then the writer the path names, then the writer's
device model when the path describes it: `withings`, `apple_health/Withings`,
`apple_health/Withings/Withings Scale`. Families and kinds here are defaults; the user's
corrections are stored with the origins and win.
"""

from __future__ import annotations

DEVICE, PHONE, APP = "device", "phone", "app"
KINDS = (DEVICE, PHONE, APP)

# HA integrations that report the phone's own sensors.
PHONE_PLATFORMS = {"mobile_app"}


def family_of(manufacturer: str, model: str) -> str:
    """A readable family name: "Apple Watch", "Google Fitbit Air", "Withings Scale"."""
    maker = manufacturer.removesuffix(" Inc.").removesuffix(" Inc").strip()
    # Fitness machines are named by a reverse-DNS id: "com.apple.health.fitnessmachinemodel.treadmill".
    model = model.rsplit(".", 1)[-1] if model.count(".") > 2 else model
    if not maker or model.lower().startswith(maker.lower()):
        return model
    return f"{maker} {model}"


def default(origin: str) -> tuple[str, str]:
    """(family, kind) of an origin nobody described: integrations and drivers are devices, an
    import's writer is an app, its device model a device."""
    parts = origin.split("/", 2)
    if parts[0].endswith("_legacy"):
        # Readings set apart until an import replaces them: never another origin's copy.
        return origin, APP
    if len(parts) == 1:
        return origin, PHONE if origin in PHONE_PLATFORMS else DEVICE
    if len(parts) == 3:
        return parts[2], DEVICE
    return parts[1], APP


def resolve(path: str, writers: dict[str, dict[str, tuple[str, str]]]) -> dict[str, tuple[str, str]]:
    """Families and kinds of one import's origins. writers: writer name: {model: (manufacturer,
    kind)}, the importer knowing its format's kinds, with "" for records that name no model. A
    writer whose records name one family only gives it to its records without a model too."""
    found = {}
    for writer, models in writers.items():
        families = {}
        for model, (manufacturer, kind) in models.items():
            if model:
                family = family_of(manufacturer, model)
                families[family] = kind
                found[f"{path}/{writer}/{model}"] = (family, kind)
        if "" in models:
            if len(families) == 1:
                found[f"{path}/{writer}"] = next(iter(families.items()))
            else:
                found[f"{path}/{writer}"] = (writer, models[""][1])
    return found
