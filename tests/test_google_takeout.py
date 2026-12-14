from datetime import date
import zipfile
from zoneinfo import ZoneInfo

from local_health.core import sources
from local_health.core.store import Store
from local_health.importers import google_takeout

ROOT = "Takeout/Google Health/"
ACTIVITY = ROOT + "Physical Activity_GoogleData/"
FITNESS = ROOT + "Health Fitness Data_GoogleData/"
FILES = {
    FITNESS + "PairedDevices.csv": "device_id,device_name\n1,Fitbit Air\n",
    ACTIVITY + "Steps/steps_2026-10.csv": (
        "timestamp,steps,data source\n"
        "2026-10-14T08:00:00Z,50,Fitbit Air\n"
        "2026-10-14T08:01:00Z,0,Fitbit Air\n"
        "2026-10-14T08:02:00Z,30,Fitbit Air\n"
        "2026-10-14T15:12:05.5Z,40,Phone Health Kit\n"
    ),
    ACTIVITY + "Heart Rate/heart_rate_2026-10-14.csv": (
        "timestamp,beats per minute,data source\n2026-10-14T08:00:00Z,62.0,Fitbit Air\n"
        "2026-10-14T08:00:02Z,63.0,Fitbit Air\n"
    ),
    ACTIVITY + "Oxygen Saturation/oxygen_saturation_2026-10-14.csv": (
        "timestamp,oxygen saturation percentage,data source\n2026-10-14T03:00:00Z,96.5,Fitbit Air\n"
        "2026-10-14T03:01:00Z,50.0,Fitbit Air\n"
    ),
    ACTIVITY + "Weight/weight.csv": (
        "timestamp,weight grams,data source\n2015-01-25T08:44:34Z,57230,Google Health App\n"
    ),
    ACTIVITY + "Daily Readiness/daily_readiness.csv": (
        "timestamp,score,data source\n2026-10-14,53,Google Health App\n2026-10-14,61,Google Health App\n"
    ),
    ACTIVITY + "Calories/calories_2026-10.csv": (
        "timestamp,calories,data source\n"
        "2026-10-13T10:00:00Z,1.05,Google Health App\n2026-10-13T10:01:00Z,1.05,Google Health App\n"
        "2026-10-14T10:00:00Z,1.05,Google Health App\n2026-10-14T10:01:00Z,3.5,Google Health App\n"
    ),
    FITNESS + "UserSleeps_2026-01-22.csv": (
        "sleep_id,minutes_asleep,start_utc_offset,sleep_start,sleep_end,data_source,algorithm_version\n"
        "1,400,+02:00,2026-10-13T22:00:00Z,2026-10-14T05:00:00Z,DERIVED,sleep_session_v1\n"
        "2,420,+02:00,2026-10-13T22:00:00Z,2026-10-14T05:00:00Z,DERIVED,sleep_session_v2\n"
    ),
    FITNESS + "UserSleepStages_2026-01-22.csv": (
        "sleep_id,sleep_stage_type,sleep_stage_start,sleep_stage_end\n"
        "1,LIGHT,2026-10-13T22:00:00Z,2026-10-14T01:00:00Z\n"
        "2,DEEP,2026-10-13T22:00:00Z,2026-10-13T23:00:00Z\n"
        "2,LIGHT,2026-10-13T23:00:00Z,2026-10-14T05:00:00Z\n"
    ),
    FITNESS + "UserSleepScores_2026-01-22.csv": "sleep_id,overall_score\n1,70.2\n2,84.9\n",
    FITNESS + "UserActivityProbabilities_2026-11-18.csv": "start,end\na,b\nc,d\n",
}


def _import(tmp_path):
    path = tmp_path / "takeout.zip"
    with zipfile.ZipFile(path, "w") as archive:
        for name, text in FILES.items():
            archive.writestr(name, text)
    store = Store(tmp_path / "h.db", ZoneInfo("Europe/Paris"))
    person = store.add_person("A")
    counts: dict[str, int] = {}
    skipped = google_takeout.load(store, str(path), person, lambda _: None, counts)
    return store, person, path, counts, skipped


def test_import_a_takeout(tmp_path):
    store, person, path, counts, skipped = _import(tmp_path)
    # A minute Fitbit could not measure is written as 50 % SpO2: left out, and said so.
    assert skipped == {"UserActivityProbabilities": 2, "Oxygen Saturation, not measured": 1}
    assert [v for _, v in store.dense_means(person, "spo2", None, 3_600_000)] == [96.5]
    assert counts["heart_rate"] == 2 and counts["weight"] == 1 and counts["steps"] == 3
    # The tracker, and the app computing from the only tracker paired, are one device.
    assert store.source("google_takeout/Fitbit Air") == ("Google Fitbit Air", sources.DEVICE)
    assert store.source("google_takeout/Google Health App") == ("Google Fitbit Air", sources.DEVICE)
    assert store.source("google_takeout/Phone Health Kit") == ("Phone", sources.PHONE)
    points = store.points(
        person, ["steps", "readiness", "total_energy", "sleep_session", "sleep_score"], None
    )
    assert points["steps"][0][1] == 120
    assert [v for _, v in points["readiness"]] == [61]
    # A day of identical minutes is the basal rate filled in, not a measurement.
    assert [v for _, v in points["total_energy"]] == [4.5]
    assert [v for _, v in points["sleep_session"]] == [420]
    assert [v for _, v in points["sleep_score"]] == [85]
    nights = store.sleep(person, "2026-10-01")
    assert [n["night"] for n in nights] == ["2026-10-14"]
    assert [s[2] for s in nights[0]["segments"]] == ["deep", "core"]


def test_import_the_same_takeout_twice(tmp_path):
    store, person, path, _, _ = _import(tmp_path)
    counts: dict[str, int] = {}
    google_takeout.load(store, str(path), person, lambda _: None, counts)
    assert not {m for m in counts if m not in ("heart_rate", "steps", "spo2")}
    assert store.points(person, ["steps"], None)["steps"][0][1] == 120
    assert date(2026, 10, 14).isoformat() in {n["night"] for n in store.sleep(person, "2026-10-01")}
