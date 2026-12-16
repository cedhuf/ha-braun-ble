# ruff: noqa: E501  (fixture lines are real export lines)
from datetime import UTC, datetime
import sqlite3
import zipfile

from local_health.core import sources
from local_health.core.store import Store
from local_health.importers import apple_health
from local_health.importers.apple_health import parse

WATCH = "&lt;&lt;HKDevice: 0x3, name:Apple Watch, manufacturer:Apple Inc., model:Watch, hardware:Watch5,4, software:9.1&gt;&gt;"
SCALE = "&lt;&lt;HKDevice: 0x1, name:Body Cardio, manufacturer:Withings, model:Withings Scale, hardware:0, firmware:2231&gt;&gt;"
TRACKER = "&lt;&lt;HKDevice: 0x2, name:Apple Watch via Apple Health, manufacturer:Withings, model:Withings Tracker&gt;&gt;"
PODS = "&lt;&lt;HKDevice: 0x4, name:AirPods, manufacturer:Apple Inc., model:0x2002&gt;&gt;"

XML = f"""<?xml version="1.0" encoding="UTF-8"?>
<HealthData locale="fr_FR">
 <Record type="HKQuantityTypeIdentifierBodyMass" sourceName="Withings" device="{SCALE}" unit="kg" startDate="2025-09-30 13:33:06 +0100" endDate="2025-09-30 13:33:06 +0100" value="70"/>
 <Record type="HKQuantityTypeIdentifierActiveEnergyBurned" sourceName="Withings" device="{TRACKER}" unit="kcal" startDate="2025-09-30 14:00:00 +0100" endDate="2025-09-30 15:00:00 +0100" value="20"/>
 <Record type="HKQuantityTypeIdentifierHeartRate" sourceName="Withings" unit="count/min" startDate="2025-09-30 03:00:00 +0100" endDate="2025-09-30 03:00:00 +0100" value="55"/>
 <Record type="HKQuantityTypeIdentifierHeartRate" sourceName="My Watch" device="{WATCH}" unit="count/min" startDate="2025-09-30 10:00:00 +0100" endDate="2025-09-30 10:00:00 +0100" value="70"/>
 <Record type="HKCategoryTypeIdentifierSleepAnalysis" sourceName="My Watch" startDate="2025-09-30 23:00:00 +0100" endDate="2025-10-01 06:00:00 +0100" value="HKCategoryValueSleepAnalysisAsleepCore"/>
 <Record type="HKQuantityTypeIdentifierEnvironmentalAudioExposure" sourceName="iPhone" device="{PODS}" unit="dBASPL" startDate="2025-09-30 10:00:00 +0100" endDate="2025-09-30 10:00:00 +0100" value="70"/>
</HealthData>
"""


def test_apple_device_and_families():
    assert apple_health.apple_device(WATCH.replace("&lt;", "<").replace("&gt;", ">")) == (
        "Apple Inc.",
        "Watch",
    )
    assert (
        apple_health.apple_device("<<HKDevice: 0x4, name:AirPods, manufacturer:Apple Inc., model:0x2002>>")
        is None
    )
    assert sources.family_of("Apple Inc.", "Watch") == "Apple Watch"
    assert sources.family_of("Withings", "Withings Scale") == "Withings Scale"
    assert sources.default("withings") == ("withings", sources.DEVICE)
    assert sources.default("mobile_app") == ("mobile_app", sources.PHONE)
    assert sources.default("apple_health/Sleep Cycle") == ("Sleep Cycle", sources.APP)
    assert sources.default("apple_health_legacy/Withings") == ("apple_health_legacy/Withings", sources.APP)


def test_import_names_the_device_behind_each_app(tmp_path):
    path = tmp_path / "export.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("export/export.xml", XML)
    batches = []
    result = parse(str(path), "person1234", batches.append, lambda _: None)
    keys = {key for b in batches for key in b.samples}
    assert ("active_energy", "Withings/Withings Tracker (Apple Watch via Apple Health)") in keys
    assert ("heart_rate", "Withings") in keys
    assert ("heart_rate", "My Watch/Watch") in keys
    weight = next(m for b in batches for m in b.measurements if m.metric == "weight")
    assert weight.extra == {"app": "Withings", "device": "Withings Scale"}
    found = sources.resolve("apple_health", result.writers)
    assert found["apple_health/Withings/Withings Scale"] == ("Withings Scale", sources.DEVICE)
    assert found["apple_health/Withings/Withings Tracker (Apple Watch via Apple Health)"][1] == sources.APP
    # Three Withings families: its records without a model stay an app of their own.
    assert found["apple_health/Withings"] == ("Withings", sources.APP)
    # One family only: the watch's sleep, which names no model, is the watch's.
    assert found["apple_health/My Watch"] == ("Apple Watch", sources.DEVICE)
    assert "iPhone" not in result.writers


def test_user_choice_survives_imports(tmp_path):
    store = Store(tmp_path / "health.db")
    store.put_sources({"apple_health/Withings": ("Withings", sources.APP)})
    store.set_source("apple_health/Withings", "Withings Sleep", sources.DEVICE)
    store.put_sources({"apple_health/Withings": ("Withings", sources.APP)})
    assert store.source("apple_health/Withings") == ("Withings Sleep", sources.DEVICE)
    assert store.source("google_health") == ("google_health", sources.DEVICE)


def test_legacy_apple_series_are_replaced_within_the_new_import(tmp_path):
    db = tmp_path / "health.db"
    store = Store(db)
    person = store.add_person("A")
    old = store.series_id(person, "heart_rate", "apple_health/Watch")
    store.add_samples(
        old, [(datetime(2020, 1, 1, 10, tzinfo=UTC), 60), (datetime(2025, 1, 1, 10, tzinfo=UTC), 61)]
    )
    store.put_sleep(person, "2025-01-02", "apple_health/Watch", [(1, 2, "core")])
    store.close()
    # Reopen as the previous schema had left it, then migrate.
    raw = sqlite3.connect(db)
    raw.execute("DROP TABLE sources")
    raw.execute("CREATE TABLE rules (person_id TEXT)")
    raw.execute("DROP TABLE day_totals")
    raw.execute("ALTER TABLE series DROP COLUMN running_total")
    for column in ("height", "birth_date", "sex"):
        raw.execute(f"ALTER TABLE persons DROP COLUMN {column}")
    raw.execute("UPDATE series SET source = 'apple_health/Watch'")
    raw.execute("UPDATE sleep_stages SET origin = 'apple_health/Watch'")
    version = raw.execute("PRAGMA user_version").fetchone()[0]
    raw.execute(f"PRAGMA user_version = {version - 5}")
    raw.commit()
    raw.close()
    store = Store(db)
    legacy = store.series_id(person, "heart_rate", "apple_health_legacy/Watch")
    assert legacy == old
    # The new import writing the same writer's hour does not take the legacy series for a copy.
    new = store.series_id(person, "heart_rate", "apple_health/Watch")
    store.add_samples(new, [(datetime(2025, 1, 1, 10, 5, tzinfo=UTC), 62)])
    assert len(store.samples(old, datetime(2025, 1, 1, tzinfo=UTC), datetime(2025, 1, 2, tzinfo=UTC))) == 1
    store.drop_legacy(
        person, "apple_health", ["Watch"], datetime(2024, 6, 1, tzinfo=UTC), datetime(2025, 6, 1, tzinfo=UTC)
    )
    # The 2020 sample was outside the new export: it stays.
    assert [
        v for _, v in store.samples(old, datetime(2019, 1, 1, tzinfo=UTC), datetime(2026, 1, 1, tzinfo=UTC))
    ] == [60]
    assert store.sleep(person, "2000-01-01") == []
