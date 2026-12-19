import pytest

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from local_health.core.discovery import measurement, recognize, to_canonical


@pytest.mark.parametrize(
    ("platform", "unique_id", "metric", "daily"),
    [
        ("withings", "withings_11541893_weight_kg", "weight", False),
        ("withings", "withings_11541893_activity_steps_today", "steps", True),
        ("withings", "withings_11541893_sleep_total_sleep_time_seconds", "sleep_session", True),
        ("google_health", "01M9_resting_heart_rate", "resting_heart_rate", True),
        ("google_health", "01M9_steps", "steps", True),
        ("google_health", "01M9_oxygen_saturation", "spo2", True),
        ("google_health", "01M9_sleep_deep", "sleep_deep", True),
        ("google_health", "01M9_distance", "distance", True),
        ("withings", "withings_1_fat_free_mass_kg", "lean_body_mass", False),
        ("withings", "withings_1_fat_mass_kg", "fat_mass", False),
        ("withings", "withings_1_sleep_rem_duration_seconds", "sleep_rem", True),
        ("withings", "withings_1_systolic_blood_pressure_mmhg", "blood_pressure_systolic", False),
        ("withings", "withings_1_skin_temperature_c", "skin_temperature", False),
        ("withings", "withings_1_body_temperature_c", "body_temperature", False),
        ("withings", "withings_1_hydration", "body_water", False),
        ("withings", "withings_1_activity_floors_climbed_today", "elevation", True),
        ("withings", "withings_1_sleep_heart_rate_min_bpm", "sleep_heart_rate_min", True),
        ("google_health", "01M9_hydration", "water_intake", True),
        ("google_health", "01M9_active_zone_minutes", "zone_minutes", True),
        ("google_health", "01M9_fat_burn_active_zone_minutes", "zone_fat_burn", True),
        ("google_health", "01M9_calories_from_fat", "fat_energy", True),
    ],
)
def test_known_integrations_are_recognised(platform, unique_id, metric, daily):
    found = recognize(platform, unique_id, None, None)
    assert (found.metric, found.daily) == (metric, daily)


def test_goals_and_unknown_suffixes_are_ignored():
    assert recognize("withings", "withings_1_weight_goal", "weight", "kg") is None
    assert recognize("google_health", "01M9_sleep_start_time", None, None) is None
    assert recognize("ha_braun_ble", "x_temperature", "temperature", "°C") is None


def test_other_integrations_fall_back_on_unit():
    assert recognize("some_scale", "abc_weight", "weight", "kg").metric == "weight"
    assert recognize("some_scale", "abc_weight_goal", "weight", "kg") is None
    assert recognize("some_band", "abc_hr", None, "bpm").metric == "heart_rate"


def test_units_convert_to_canonical():
    assert to_canonical("sleep_session", 7.5, "h") == 450
    assert to_canonical("weight", 176.37, "lb") == pytest.approx(80.0, abs=0.01)
    assert to_canonical("body_temperature", 98.6, "°F") == pytest.approx(37.0)
    assert to_canonical("respiratory_rate", 14.2, "br/min") == 14.2
    assert to_canonical("steps", 8000, None) == 8000
    assert to_canonical("sleep_deep", 0.25, "h") == 15
    assert to_canonical("distance", 145.43, "m") == pytest.approx(0.14543)
    assert to_canonical("height", 1.72, "m") == pytest.approx(172)
    assert to_canonical("sleep_wake_count", 3, "times") == 3
    assert to_canonical("zone_cardio", 12, None) == 12
    assert to_canonical("vascular_age", 41, None) == 41
    assert to_canonical("sleep_latency", 540, "s") == 9
    assert to_canonical("total_energy", 2400, "calories") == 2400
    assert to_canonical("active_energy", 4.67, "calories") == 4.67
    assert to_canonical("floors", 3, "") == 3
    with pytest.raises(ValueError):
        to_canonical("weight", 3, "stone")


def test_state_to_measurement():
    paris = ZoneInfo("Europe/Paris")
    changed = datetime(2026, 12, 11, 22, 44, tzinfo=UTC)  # 23:44 in Paris
    link = {"metric": "resting_heart_rate", "daily": True, "platform": "google_health", "person_id": "p"}
    daily = measurement(link, "sensor.rhr", "74", "bpm", changed, paris)
    assert (daily.id, daily.measured_at) == ("sensor.rhr@2026-12-11", datetime(2026, 12, 11, tzinfo=paris))
    weight = {**link, "metric": "weight", "daily": False}
    spot = measurement(weight, "sensor.w", "176.37", "lb", changed, paris)
    assert spot.measured_at == changed
    assert spot.value == pytest.approx(80.0, abs=0.01)
    assert measurement(link, "sensor.rhr", "n/a", "bpm", changed, paris) is None


def test_google_health_sleep_is_a_session_with_its_end_and_start():
    from local_health.core.discovery import session_sensors

    assert session_sensors("google_health", "01ABC_sleep_asleep") == (
        "01ABC_sleep_end_time",
        "01ABC_sleep_start_time",
    )
    assert session_sensors("google_health", "01ABC_sleep_deep")[0] == "01ABC_sleep_end_time"
    assert session_sensors("google_health", "01ABC_steps") is None
    assert session_sensors("withings", "x_sleep_deep_duration_seconds") is None
