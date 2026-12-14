"""Moving a Braun Health BLE 0.1.21 install over, in a real Home Assistant."""

from datetime import timedelta

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import StatisticData, StatisticMeanType, StatisticMetaData
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
    statistics_during_period,
)
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done

from custom_components.local_health.const import DOMAIN
from custom_components.local_health.core.store import Store
from custom_components.local_health.migrate import LEGACY, async_import_legacy


async def test_a_braun_health_ble_device_moves_over(recorder_mock, hass, tmp_path):
    # As Braun Health BLE 0.1.21 left it: the entry, a person subentry, entities, statistics.
    old = MockConfigEntry(
        domain=LEGACY,
        unique_id="AA:BB:CC:DD:EE:FF",
        title="ThermoScan 7",
        data={"address": "AA:BB:CC:DD:EE:FF", "model": "IRT6575", "auth_key": "a1", "enc_key": "e1"},
        options={"notify": ["mobile_app_phone"]},
        subentries_data=[
            ConfigSubentryData(
                data={"name": "Cédric"}, subentry_type="person", title="Cédric", unique_id=None
            )
        ],
    )
    old.add_to_hass(hass)
    sub_id = next(iter(old.subentries))
    ent_reg = er.async_get(hass)
    ent_reg.async_get_or_create(
        "sensor",
        LEGACY,
        f"{sub_id}_temperature",
        suggested_object_id="cedric_temperature",
        config_entry=old,
        config_subentry_id=sub_id,
    )
    ent_reg.async_get_or_create(
        "sensor",
        LEGACY,
        "AA:BB:CC:DD:EE:FF_battery",
        suggested_object_id="thermoscan_battery",
        config_entry=old,
    )
    hour = dt_util.utcnow().replace(minute=0, second=0, microsecond=0) - timedelta(hours=3)
    async_add_external_statistics(
        hass,
        StatisticMetaData(
            mean_type=StatisticMeanType.ARITHMETIC,
            has_sum=False,
            name="Cédric ThermoScan 7",
            source=LEGACY,
            statistic_id=f"{LEGACY}:{sub_id.lower()}_temperature",
            unit_class="temperature",
            unit_of_measurement="°C",
        ),
        [StatisticData(start=hour, mean=37.1, min=36.9, max=37.3)],
    )
    await async_wait_recording_done(hass)

    entry = MockConfigEntry(domain=DOMAIN)
    entry.add_to_hass(hass)
    store = Store(tmp_path / "health.db")
    kept = await async_import_legacy(hass, entry, store)
    await async_wait_recording_done(hass)

    assert not hass.config_entries.async_entries(LEGACY)
    (device,) = entry.subentries.values()
    (person,) = store.persons()
    assert person["name"] == "Cédric"
    assert device.unique_id == "AA:BB:CC:DD:EE:FF"
    assert {k: device.data[k] for k in ("auth_key", "enc_key", "notify", "people")} == {
        "auth_key": "a1",
        "enc_key": "e1",
        "notify": ["mobile_app_phone"],
        "people": [{"person_id": person["id"]}],
    }
    assert kept[device.subentry_id]["pending"] == []

    # Entity ids stay, under Local Health.
    temperature = ent_reg.async_get("sensor.cedric_temperature")
    assert (temperature.platform, temperature.unique_id) == (
        DOMAIN,
        f"AA:BB:CC:DD:EE:FF_{person['id']}_temperature",
    )
    assert ent_reg.async_get("sensor.thermoscan_battery").unique_id == "AA:BB:CC:DD:EE:FF_battery"

    # Statistics move to the new id, and into the store as hourly readings.
    new_id = f"{DOMAIN}:{person['id']}_body_temperature"
    rows = await get_instance(hass).async_add_executor_job(
        statistics_during_period, hass, hour - timedelta(days=1), None, {new_id}, "hour", None, {"mean"}
    )
    assert [r["mean"] for r in rows[new_id]] == [37.1]
    (reading,) = store.measurements(person["id"], "body_temperature", hour, hour + timedelta(hours=1))
    assert reading.value == 37.1
    store.close()
