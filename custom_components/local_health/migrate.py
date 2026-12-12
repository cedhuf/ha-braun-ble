"""Take over the devices of ha_braun_ble, the integration Local Health replaces."""

from __future__ import annotations

from datetime import UTC, datetime
import logging
import os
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
from .core.store import Store
from .devices import PROFILES
from .devices.device import statistic_id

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
            if ha_person := sub.data.get("person"):
                pid = await hass.async_add_executor_job(store.person_for_ha, ha_person, name)
            else:
                same = next((p for p in persons if p["name"] == name and not p["ha_person"]), None)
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
                disabled_by=er.RegistryEntryDisabler.USER if entity.disabled_by else None,
            )

        # The recorder only renames its own statistics, so external ones are copied, then cleared.
        recorder = get_instance(hass)
        for sub_id, pid in people.items():
            name = next(s.title for s in old.subentries.values() if s.subentry_id == sub_id)
            for statistic in profile.kind.statistics:
                old_id = f"{LEGACY}:{sub_id.lower()}_{statistic.field}"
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
                    continue
                async_add_external_statistics(
                    hass,
                    StatisticMetaData(
                        mean_type=StatisticMeanType.ARITHMETIC,
                        has_sum=False,
                        name=f"{name} {old.title}{statistic.name_suffix}",
                        source=DOMAIN,
                        statistic_id=statistic_id(pid, profile.kind.metrics[statistic.field]),
                        unit_class=statistic.unit_class,
                        unit_of_measurement=statistic.unit,
                    ),
                    [
                        StatisticData(
                            start=dt_util.utc_from_timestamp(r["start"]),
                            mean=r["mean"],
                            min=r["min"],
                            max=r["max"],
                        )
                        for r in rows[old_id]
                    ],
                )
                recorder.async_clear_statistics([old_id])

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
