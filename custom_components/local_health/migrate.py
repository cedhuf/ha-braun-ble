"""Take over the devices of ha_braun_ble, the integration Local Health replaces."""

from __future__ import annotations

from datetime import UTC, datetime
import logging
import os
import unicodedata
from types import MappingProxyType
from typing import Any

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import StatisticData, StatisticMeanType, StatisticMetaData
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
    statistics_during_period,
)
from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.helpers.storage import Store as HAStore
from homeassistant.util import dt as dt_util

from .const import (
    CONF_ADDRESS,
    CONF_ALWAYS_ASK,
    CONF_AUTH_KEY,
    CONF_DEFAULT_PERSON,
    CONF_DISABLED,
    CONF_ENC_KEY,
    CONF_MODEL,
    CONF_NOTIFY,
    CONF_PEOPLE,
    DOMAIN,
    SUBENTRY_DEVICE,
)
from .core.model import Measurement
from .core.store import Store
from .devices import PROFILES
from .devices.device import statistic_id
from .devices.kinds import Statistic

_LOGGER = logging.getLogger(__name__)
LEGACY = "ha_braun_ble"


async def async_import_legacy(
    hass: HomeAssistant, entry: ConfigEntry, store: Store
) -> dict[str, dict[str, Any]]:
    """Move every ha_braun_ble device into a subentry; return what each one kept, by subentry id.

    Entity ids and long-term statistics are carried over, so dashboards and history keep working.
    """
    imported: dict[str, dict[str, Any]] = {}
    for old in hass.config_entries.async_entries(LEGACY):
        address = old.unique_id or old.data[CONF_ADDRESS]
        profile = PROFILES.get(old.data.get(CONF_MODEL, "IRT6575"), PROFILES["IRT6575"])
        persons = await hass.async_add_executor_job(store.persons)

        # Old person subentries become Local Health people.
        people: dict[str, str] = {}
        rows = []
        for sub in old.subentries.values():
            if sub.subentry_type != "person":
                continue
            name = sub.data.get("name") or sub.title
            ha_person = sub.data.get("person") or next(
                (
                    s.entity_id
                    for s in hass.states.async_all("person")
                    if fold(s.attributes.get("friendly_name", "")) == fold(name)
                ),
                None,
            )
            if ha_person:
                pid = await hass.async_add_executor_job(store.person_for_ha, ha_person, name)
            else:
                same = next((p for p in persons if fold(p["name"]) == fold(name)), None)
                pid = same["id"] if same else await hass.async_add_executor_job(store.add_person, name)
            people[sub.subentry_id] = pid
            rows.append(
                {"person_id": pid, **({"device_user": u} if (u := sub.data.get("device_user")) else {})}
            )

        data: dict[str, Any] = {
            CONF_ADDRESS: address,
            CONF_MODEL: profile.model_id,
            CONF_PEOPLE: rows,
            CONF_NOTIFY: old.options.get(CONF_NOTIFY, []),
            CONF_DISABLED: old.disabled_by is not None,
        }
        for key in (CONF_AUTH_KEY, CONF_ENC_KEY):
            if key in old.data:
                data[key] = old.data[key]
        if profile.device_users:
            data[CONF_ALWAYS_ASK] = old.options.get(CONF_ALWAYS_ASK, False)
        else:
            data[CONF_DEFAULT_PERSON] = people.get(old.options.get(CONF_DEFAULT_PERSON) or "")

        # Entity ids, by the unique id each entity gets here.
        ent_reg = er.async_get(hass)
        entities: dict[str, er.RegistryEntry] = {}
        for entity in er.async_entries_for_config_entry(ent_reg, old.entry_id):
            unique_id = entity.unique_id
            for sub_id, pid in people.items():
                if unique_id.startswith(f"{sub_id}_"):
                    unique_id = f"{address}_{pid}_{unique_id.removeprefix(f'{sub_id}_')}"
            entities[unique_id] = entity

        legacy_state = HAStore(hass, 1, f"{LEGACY}.{old.entry_id}")
        state = await legacy_state.async_load() or {}
        if isinstance(state, list):
            state = {"pending": state}

        # The keys are saved in the new subentry before the old entry goes.
        existing = next((s for s in entry.subentries.values() if s.unique_id == address), None)
        if existing is None:
            existing = ConfigSubentry(
                data=MappingProxyType(data), subentry_type=SUBENTRY_DEVICE, title=old.title, unique_id=address
            )
            hass.config_entries.async_add_subentry(entry, existing)
        # Removing the old entry frees its entity ids before the new entities claim them.
        await hass.config_entries.async_remove(old.entry_id)

        for unique_id, entity in entities.items():
            ent_reg.async_get_or_create(
                entity.domain,
                DOMAIN,
                unique_id,
                suggested_object_id=entity.entity_id.split(".", 1)[1],
                config_entry=entry,
                config_subentry_id=existing.subentry_id,
                # Disabled with the old entry means nothing once the device is imported.
                disabled_by=None
                if entity.disabled_by in (None, er.RegistryEntryDisabler.CONFIG_ENTRY)
                else entity.disabled_by,
            )

        for sub_id, pid in people.items():
            name = next(s.title for s in old.subentries.values() if s.subentry_id == sub_id)
            for statistic in profile.kind.statistics:
                metric = profile.kind.metrics[statistic.field]
                rows = await _async_move_statistics(
                    hass,
                    f"{LEGACY}:{sub_id.lower()}_{statistic.field}",
                    statistic_id(pid, metric),
                    f"{name} {old.title}{statistic.name_suffix}",
                    statistic,
                )
                # The old integration kept no individual readings, only these hourly means.
                await hass.async_add_executor_job(
                    store.add_measurements,
                    [
                        Measurement(
                            id=f"{address}_{LEGACY}_{metric}_{int(r['start'])}",
                            metric=metric,
                            value=r["mean"],
                            measured_at=dt_util.utc_from_timestamp(r["start"]),
                            source=profile.manufacturer.lower(),
                            person_id=pid,
                            extra={
                                "imported_from": LEGACY,
                                "hourly_mean": True,
                                "min": r["min"],
                                "max": r["max"],
                            },
                        )
                        for r in rows
                        if r.get("mean") is not None
                    ],
                )

        imported[existing.subentry_id] = {
            "pending": state.get("pending", []),
            "latest": state.get("latest_record", {}),
            "last_synced": state.get("last_synced"),
        }
        await legacy_state.async_remove()
        _LOGGER.info("Imported %s (%s) from %s", old.title, address, LEGACY)

    if os.path.isdir(hass.config.path("custom_components", LEGACY)):
        ir.async_create_issue(
            hass,
            DOMAIN,
            "legacy_folder",
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="legacy_folder",
        )
    else:
        ir.async_delete_issue(hass, DOMAIN, "legacy_folder")
    return imported


def fold(name: str) -> str:
    """A name compared without case or accents: "Cedric" is "Cédric"."""
    return (
        "".join(c for c in unicodedata.normalize("NFD", name) if not unicodedata.combining(c))
        .casefold()
        .strip()
    )


async def _async_move_statistics(
    hass: HomeAssistant, old_id: str, new_id: str, name: str, statistic: Statistic
) -> list[dict[str, Any]]:
    """Copy hourly statistics to a new id, then clear the old one; external ones cannot be renamed."""
    recorder = get_instance(hass)
    rows = await recorder.async_add_executor_job(
        statistics_during_period,
        hass,
        datetime(2000, 1, 1, tzinfo=UTC),
        None,
        {old_id},
        "hour",
        None,
        {"mean", "min", "max"},
    )
    if not rows.get(old_id):
        return []
    async_add_external_statistics(
        hass,
        StatisticMetaData(
            mean_type=StatisticMeanType.ARITHMETIC,
            has_sum=False,
            name=name,
            source=DOMAIN,
            statistic_id=new_id,
            unit_class=statistic.unit_class,
            unit_of_measurement=statistic.unit,
        ),
        [
            StatisticData(
                start=dt_util.utc_from_timestamp(r["start"]), mean=r["mean"], min=r["min"], max=r["max"]
            )
            for r in rows[old_id]
        ],
    )
    recorder.async_clear_statistics([old_id])
    return rows[old_id]


async def async_merge_import_duplicates(hass: HomeAssistant, entry: ConfigEntry, store: Store) -> None:
    """Merge people the first import created twice: "Cedric" next to the HA person "Cédric".

    Runs once. Device people, entity unique ids and statistics follow the merged person.
    """
    if await hass.async_add_executor_job(store.setting, "import_duplicates_merged"):
        return
    persons = await hass.async_add_executor_job(store.persons)
    linked = [p for p in persons if p["ha_person"]]
    ent_reg = er.async_get(hass)
    for dup in (p for p in persons if not p["ha_person"]):
        matches = [p for p in linked if fold(p["name"]) == fold(dup["name"])]
        if len(matches) != 1:
            continue
        target = matches[0]["id"]
        await hass.async_add_executor_job(store.merge_person, dup["id"], target)
        for subentry in entry.get_subentries_of_type(SUBENTRY_DEVICE):
            data = dict(subentry.data)
            rows = {}
            for row in data.get(CONF_PEOPLE, []):
                pid = target if row["person_id"] == dup["id"] else row["person_id"]
                rows.setdefault(pid, {**row, "person_id": pid})
            data[CONF_PEOPLE] = list(rows.values())
            if data.get(CONF_DEFAULT_PERSON) == dup["id"]:
                data[CONF_DEFAULT_PERSON] = target
            if data != dict(subentry.data):
                hass.config_entries.async_update_subentry(entry, subentry, data=data)
            profile = PROFILES[data[CONF_MODEL]]
            for statistic in profile.kind.statistics:
                metric = profile.kind.metrics[statistic.field]
                await _async_move_statistics(
                    hass,
                    statistic_id(dup["id"], metric),
                    statistic_id(target, metric),
                    f"{matches[0]['name']} {subentry.title}{statistic.name_suffix}",
                    statistic,
                )
        for entity in er.async_entries_for_config_entry(ent_reg, entry.entry_id):
            if f"_{dup['id']}_" in entity.unique_id:
                new_unique_id = entity.unique_id.replace(dup["id"], target)
                if ent_reg.async_get_entity_id(entity.domain, DOMAIN, new_unique_id):
                    ent_reg.async_remove(entity.entity_id)
                else:
                    ent_reg.async_update_entity(entity.entity_id, new_unique_id=new_unique_id)
        _LOGGER.info("Merged the imported person %s into %s", dup["name"], matches[0]["name"])
    await hass.async_add_executor_job(store.set_setting, "import_duplicates_merged", "1")
