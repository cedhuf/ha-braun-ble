from datetime import UTC, datetime, timedelta
import random

import pytest

from local_health.core import series
from local_health.core.model import Measurement
from local_health.core.store import Store, to_ms

T0 = datetime(2026, 12, 12, 8, 0, tzinfo=UTC)


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "health.db")
    yield s
    s.close()


def reading(i, value, person=None, metric="blood_pressure_systolic"):
    return Measurement(
        id=f"braun:{i}",
        metric=metric,
        value=value,
        measured_at=T0 + timedelta(minutes=i),
        source="braun",
        person_id=person,
        extra={"cuff": "left"},
    )


def test_measurements_are_deduplicated_and_kept_across_reopen(tmp_path):
    store = Store(tmp_path / "health.db")
    person = store.add_person("Cédric", "person.cedric")
    assert len(store.add_measurements([reading(0, 120, person), reading(1, 130, person)])) == 2
    assert store.add_measurements([reading(1, 130, person), reading(2, 140, person)]) == [
        reading(2, 140, person)
    ]
    store.close()

    store = Store(tmp_path / "health.db")
    rows = store.measurements(person, "blood_pressure_systolic", T0, T0 + timedelta(hours=1))
    assert [r.value for r in rows] == [120, 130, 140]
    assert rows[0].extra == {"cuff": "left"} and rows[0].measured_at == T0
    store.close()


def test_corrections_are_logged(store):
    child = store.add_person("Child")
    store.add_measurements([reading(0, 38.2, metric="body_temperature")])
    assert store.reattribute("braun:0", child).person_id == child
    store.delete_measurement("braun:0")
    assert store.measurements(child, "body_temperature", T0, T0 + timedelta(hours=1)) == []
    log = [r[0] for r in store._db.execute("SELECT operation FROM changes ORDER BY id")]
    assert log == ["add_person", "reattribute", "delete_measurement"]


def test_local_person_links_to_ha_person_later(store):
    child = store.add_person("Child")
    store.link_person(child, "person.child")
    assert store.persons()[0]["ha_person"] == "person.child"


def test_dense_samples_are_lossless_and_idempotent(store):
    person = store.add_person("Cédric")
    hr = store.series_id(person, "heart_rate", "espband")
    assert store.series_id(person, "heart_rate", "espband") == hr
    samples = [(T0 + timedelta(seconds=s), random.randint(50, 150)) for s in range(0, 7200)]
    hours = store.add_samples(hr, samples)
    assert hours == [T0, T0 + timedelta(hours=1)]
    store.add_samples(hr, samples[100:200])
    assert store.samples(hr, T0, T0 + timedelta(hours=2)) == samples

    rows = store.rollups(hr, "hour", T0, T0 + timedelta(hours=2))
    assert [r["count"] for r in rows] == [3600, 3600]
    first = [v for _, v in samples[:3600]]
    assert rows[0]["mean"] == pytest.approx(sum(first) / 3600)
    assert rows[0]["min"] == min(first) and rows[0]["max"] == max(first)
    assert len(store.rollups(hr, "minute", T0, T0 + timedelta(hours=2))) == 120


def test_irregular_samples_keep_their_timestamps(store):
    rr = store.series_id(None, "rr_interval", "espband")
    assert store.series_id(None, "rr_interval", "espband") == rr
    moment, samples = T0, []
    for _ in range(500):
        interval = random.randint(600, 1100)
        moment += timedelta(milliseconds=interval)
        samples.append((moment, interval))
    store.add_samples(rr, samples)
    assert store.samples(rr, T0, T0 + timedelta(hours=1)) == samples


def test_a_value_finer_than_the_resolution_is_refused(store):
    temperature = store.series_id(None, "body_temperature", "espband")
    store.add_samples(temperature, [(T0, 36.57)])
    with pytest.raises(ValueError):
        store.add_samples(temperature, [(T0, 36.575)])
    assert store.samples(temperature, T0, T0 + timedelta(minutes=1)) == [(T0, 36.57)]


def test_same_time_different_values_are_both_kept():
    assert series.merge([(0, 60)], [(0, 61), (0, 60)]) == [(0, 60, 0), (0, 61, 0)]


def test_durations_are_kept_and_instants_stay_version_1():
    instants = series.encode([(0, 60), (1000, 61)])
    assert instants[0] == 1
    assert series.decode_spans(instants) == [(0, 60, 0), (1000, 61, 0)]
    spans = series.encode([(0, 600, 489_000), (600_000, 100, 0)])
    assert spans[0] == 2
    assert series.decode_spans(spans) == [(0, 600, 489_000), (600_000, 100, 0)]
    assert series.decode(spans) == [(0, 600), (600_000, 100)]
    # A sample stored without its duration, then imported again with it, keeps the duration once.
    assert series.merge([(0, 600, 0)], [(0, 600, 489_000)]) == [(0, 600, 489_000)]


def test_add_samples_keeps_durations(store):
    person = store.add_person("A")
    steps = store.series_id(person, "steps", "apple_health/Watch/Watch")
    store.add_samples(steps, [(T0, 600, 489_000), (T0 + timedelta(minutes=20), 100)])
    data = store._db.execute("SELECT data FROM blocks WHERE series_id = ?", (steps,)).fetchone()[0]
    assert [d for *_, d in series.decode_spans(data)] == [489_000, 0]
    assert store.samples(steps, T0, T0 + timedelta(hours=1)) == [(T0, 600), (T0 + timedelta(minutes=20), 100)]


def test_naive_time_is_refused():
    with pytest.raises(ValueError):
        Measurement(id="x", metric="weight", value=80, measured_at=datetime(2026, 1, 1), source="test")


def test_pause_holds_writes_until_resume(store):
    import threading

    store.pause()
    done = threading.Event()
    writer = threading.Thread(target=lambda: (store.add_person("Late"), done.set()))
    writer.start()
    assert not done.wait(0.2)
    store.resume()
    assert done.wait(2)
    writer.join()
    store.resume()
    assert [p["name"] for p in store.persons()] == ["Late"]


def test_latest_gives_the_newest_reading_per_person_and_metric(store):
    person = store.add_person("Cédric")
    store.add_measurements([reading(0, 120, person), reading(5, 135, person), reading(2, 128, person)])
    store.add_measurements([reading(9, 37.2, None, "body_temperature")])
    assert store.latest() == [
        {
            "person_id": person,
            "metric": "blood_pressure_systolic",
            "value": 135,
            "unit": "mmHg",
            "measured_at": (T0 + timedelta(minutes=5)).isoformat(),
        }
    ]


def test_daily_values_keep_one_row_per_day(store):
    person = store.person_for_ha("person.cedric", "Cédric")
    assert store.person_for_ha("person.cedric", "Cédric") == person

    def steps(value, minutes):
        return Measurement(
            id="sensor.steps@2026-12-12",
            metric="steps",
            value=value,
            source="withings",
            person_id=person,
            measured_at=T0 + timedelta(minutes=minutes),
            extra={"entity_id": "sensor.steps"},
        )

    assert store.put_daily(steps(1200, 0))
    assert store.put_daily(steps(4300, 0))
    assert not store.put_daily(steps(4300, 0))
    # A row stored under an older timestamp moves to the new one.
    assert store.put_daily(steps(4300, 90))
    rows = store.measurements(person, "steps", T0, T0 + timedelta(days=1))
    assert [(r.value, r.measured_at) for r in rows] == [(4300, T0 + timedelta(minutes=90))]
    assert store.last_values() == {"sensor.steps": 4300}


def test_links_are_logged_and_removable(store):
    person = store.add_person("Cédric")
    link = {
        "entity_id": "sensor.w",
        "config_entry_id": "c1",
        "platform": "withings",
        "metric": "weight",
        "person_id": person,
        "daily": False,
    }
    store.link([link])
    assert store.links()[0]["metric"] == "weight"
    store.unlink(["sensor.w", "sensor.unknown"])
    assert store.links() == []
    store.mark_seen(["c1", "c1"])
    assert store.seen_entries() == {"c1"}


def test_settings_round_trip(store):
    assert store.setting("onboarded") is None
    store.set_setting("onboarded", "1")
    assert store.setting("onboarded") == "1"


def test_merge_person_moves_measurements_and_links(store):
    target = store.person_for_ha("person.cedric", "Cédric")
    duplicate = store.add_person("Cedric")
    store.add_measurements(
        [Measurement(id="m1", metric="pulse", value=60, source="braun", person_id=duplicate, measured_at=T0)]
    )
    store.link(
        [
            {
                "entity_id": "sensor.w",
                "config_entry_id": "c",
                "platform": "withings",
                "metric": "weight",
                "person_id": duplicate,
                "daily": False,
            }
        ]
    )
    store.merge_person(duplicate, target)
    assert [p["id"] for p in store.persons()] == [target]
    assert store.measurements(target, "pulse", T0, T0 + timedelta(hours=1))[0].id == "m1"
    assert store.links()[0]["person_id"] == target


def test_points_per_metric_oldest_first(store):
    pid = store.add_person("Léa")
    store.add_measurements(
        [
            Measurement(
                id="b",
                metric="weight",
                value=61.0,
                source="x",
                person_id=pid,
                measured_at=T0 + timedelta(days=1),
            ),
            Measurement(id="a", metric="weight", value=60.0, source="x", person_id=pid, measured_at=T0),
            Measurement(id="c", metric="pulse", value=70, source="x", person_id=pid, measured_at=T0),
        ]
    )
    points = store.points(pid, ["weight", "steps"], None)
    assert [v for _, v in points["weight"]] == [60.0, 61.0]
    assert points["steps"] == []
    assert store.points(pid, ["weight"], T0 + timedelta(hours=1))["weight"] == [
        [to_ms(T0 + timedelta(days=1)), 61.0]
    ]


def test_dense_series_in_latest_and_means(tmp_path):
    store = Store(tmp_path / "h.db")
    person = store.add_person("A")
    series_id = store.series_id(person, "heart_rate", "apple_health")
    start = datetime(2026, 1, 1, 10, tzinfo=UTC)
    samples = [(start, 60), (start + timedelta(minutes=30), 80), (start + timedelta(hours=1), 70)]
    store.add_samples(series_id, samples)
    latest = {r["metric"]: r for r in store.latest()}
    assert latest["heart_rate"]["value"] == 70
    hourly = store.dense_means(person, "heart_rate", None, 3_600_000)
    assert [v for _, v in hourly] == [70, 70]
    daily = store.dense_means(person, "heart_rate", None, 86_400_000)
    assert daily[0][1] == 70


def test_counter_samples_stay_out_of_latest_and_means(store):
    person = store.add_person("A")
    day = datetime(2026, 12, 12, tzinfo=UTC)
    total = Measurement(id="d", metric="steps", value=8120, measured_at=day, source="apple", person_id=person)
    store.put_daily(total)
    iphone = store.series_id(person, "steps", "apple_health/iPhone")
    store.add_samples(iphone, [(day + timedelta(hours=18), 42)])
    assert [r["value"] for r in store.latest() if r["metric"] == "steps"] == [8120]
    assert store.dense_means(person, "steps", None, 3_600_000) == []


def test_drop_daily_except_keeps_listed_rows_and_logs(tmp_path):
    store = Store(tmp_path / "h.db")
    person = store.add_person("A")
    day = datetime(2026, 1, 1, tzinfo=UTC)
    for i in range(3):
        store.put_daily(
            Measurement(
                id=f"d{i}",
                metric="steps",
                value=100,
                measured_at=day + timedelta(days=i),
                source="apple_health",
                person_id=person,
            )
        )
    span = (day + timedelta(days=1), day + timedelta(days=2))
    # d0 is outside the new export's span: kept even though the export lacks it.
    assert store.drop_daily_except(person, "apple_health", "steps", {"d2"}, span) == 1
    left = store.measurements(person, "steps", day, day + timedelta(days=5))
    assert sorted(m.id for m in left) == ["d0", "d2"]


def test_copy_and_csv_export(tmp_path):
    import csv
    import io
    import zipfile

    store = Store(tmp_path / "h.db")
    a, b = store.add_person("A"), store.add_person("B")
    at = datetime(2026, 1, 1, 8, tzinfo=UTC)
    store.add_measurements(
        [
            Measurement(id="w", metric="weight", value=60.5, measured_at=at, source="x", person_id=a),
            Measurement(
                id="t", metric="body_temperature", value=37.1, measured_at=at, source="x", person_id=b
            ),  # noqa: E501
        ]
    )
    store.add_samples(store.series_id(a, "heart_rate", "x"), [(at, 61), (at + timedelta(seconds=1), 62)])

    store.copy_to(tmp_path / "copy.db")
    assert Store(tmp_path / "copy.db").persons() == store.persons()

    store.export_csv(tmp_path / "a.zip", a)
    with zipfile.ZipFile(tmp_path / "a.zip") as archive:
        names = archive.namelist()
        read = {n: list(csv.DictReader(io.TextIOWrapper(archive.open(n), "utf-8"))) for n in names}
    assert [p["name"] for p in read["persons.csv"]] == ["A"]
    assert [(m["metric"], m["value"], m["unit"], m["measured_at"]) for m in read["measurements.csv"]] == [
        ("weight", "60.5", "kg", "2026-01-01T08:00:00Z")
    ]
    assert [s["value"] for s in read["samples.csv"]] == ["61", "62"]

    store.export_csv(tmp_path / "all.zip")
    with zipfile.ZipFile(tmp_path / "all.zip") as archive:
        assert len(list(csv.DictReader(io.TextIOWrapper(archive.open("measurements.csv"), "utf-8")))) == 2


def test_readings_and_hours(tmp_path):
    store = Store(tmp_path / "h.db")
    p = store.add_person("A")
    at = datetime(2026, 1, 1, 8, tzinfo=UTC)
    store.add_measurements(
        [
            Measurement(
                id=f"w{i}",
                metric="weight",
                value=60 + i,
                measured_at=at + timedelta(days=i),
                source="apple_health",
                person_id=p,
                extra={"app": "Withings"},
            )
            for i in range(5)
        ]
        + [Measurement(id="b", metric="weight", value=61, measured_at=at, source="braun", person_id=p)]
    )
    page = store.readings(p, ["weight"], None, 3)
    assert [r["id"] for r in page] == ["w4", "w3", "w2"]
    assert page[0]["origin"] == "apple_health/Withings"
    older = store.readings(p, ["weight"], page[-1]["measured_at"], 10)
    assert {r["id"] for r in older} == {"w1", "w0", "b"}

    hr = store.series_id(p, "heart_rate", "apple_health")
    store.add_samples(hr, [(at, 60), (at + timedelta(minutes=10), 70), (at + timedelta(hours=1), 80)])
    hours = store.hours(p, "heart_rate", None, 10)
    assert [(h["count"], h["mean"]) for h in hours] == [(1, 80), (2, 65)]
    assert store.delete_hour(p, "heart_rate", hours[1]["hour"]) == 2
    assert [h["count"] for h in store.hours(p, "heart_rate", None, 10)] == [1]
    assert store.samples(hr, at - timedelta(hours=1), at + timedelta(hours=3)) == [
        (at + timedelta(hours=1), 80)
    ]


def test_sleep_and_recent(tmp_path):
    store = Store(tmp_path / "h.db")
    p = store.add_person("A")
    store.put_sleep(p, "2026-01-02", "apple_health/Watch", [(1, 2, "core"), (2, 3, "deep")])
    store.put_sleep(p, "2026-01-02", "apple_health/Watch", [(5, 6, "rem")])
    store.put_sleep(p, "2025-12-01", "apple_health/Watch", [(0, 1, "core")])
    assert store.sleep(p, "2026-01-01") == [
        {"night": "2026-01-02", "origin": "apple_health/Watch", "segments": [[5, 6, "rem"]]}
    ]
    at = datetime(2026, 1, 1, 8, tzinfo=UTC)
    store.add_measurements(
        [
            Measurement(
                id=f"r{i}",
                metric="weight",
                value=60,
                measured_at=at + timedelta(hours=i),
                source="braun",
                person_id=p,
            )
            for i in range(3)
        ]
    )
    assert [r["id"] for r in store.recent(2)] == ["r2", "r1"]


def test_day_and_means(store):
    person = store.add_person("A")
    day = datetime(2026, 12, 12, tzinfo=UTC)

    def steps(i, value):
        at = day - timedelta(days=i)
        return Measurement(
            id=f"s{i}", metric="steps", value=value, measured_at=at, source="x", person_id=person
        )

    store.add_measurements([steps(0, 8000), steps(1, 6000), steps(2, 10000), steps(9, 99999)])
    assert [r["value"] for r in store.day(person, day, day + timedelta(days=1))] == [8000]
    assert store.means(person, ["steps", "weight"], day - timedelta(days=7), day) == {"steps": 8000}


def test_counted_hours_from_amounts_and_running_totals(store):
    person = store.add_person("A")
    day = datetime(2026, 12, 12, tzinfo=UTC)
    watch = store.series_id(person, "steps", "apple_health/Watch")
    store.add_samples(watch, [(day + timedelta(hours=8, minutes=m), v) for m, v in ((5, 300), (40, 200))])
    google = store.series_id(person, "steps", "google_health", running_total=True)
    running = [(9, 100), (10, 900), (11, 1500)]
    store.add_samples(google, [(day + timedelta(hours=h), v) for h, v in running])
    hour = 3_600_000
    base = int(day.timestamp() * 1000)
    # Google, a device, ranks before "Watch", an app nobody described; its running total covers
    # the morning from midnight, so the watch's two instants are not counted on top.
    hours = store.counted_hours(person, "steps", day, day + timedelta(days=1))
    # A state shows what was counted before it: its rise belongs to the hour that ends there.
    assert hours == [[base + 8 * hour, 100], [base + 9 * hour, 800], [base + 10 * hour, 600]]


def test_sleep_keeps_every_app_and_shows_the_longest(store):
    person = store.add_person("A")
    store.put_sleep(person, "2026-12-12", "apple_health/Phone", [(0, 100, "core"), (0, 500, "inbed")])
    store.put_sleep(person, "2026-12-12", "apple_health/Watch", [(0, 300, "core"), (300, 400, "deep")])
    store.put_sleep(person, "2026-12-12", "apple_health/Phone", [(0, 100, "core"), (0, 500, "inbed")])
    (night,) = store.sleep(person, "2026-12-01")
    assert night["origin"] == "apple_health/Watch"
    with store._lock:
        assert store._db.execute("SELECT count(*) FROM sleep_stages").fetchone()[0] == 4
    # The person's order wins over the longest night.
    store.set_source("apple_health/Phone", "Phone", "phone")
    store.set_order(person, {"sleep_session": ["Phone"]})
    assert store.sleep(person, "2026-12-01")[0]["origin"] == "apple_health/Phone"


def test_drop_series(store):
    person = store.add_person("A")
    sid = store.series_id(person, "heart_rate", "apple_health")
    store.add_samples(sid, [(datetime(2026, 12, 12, tzinfo=UTC), 60)])
    store.drop_series(person, "heart_rate", "apple_health")
    assert store.hours(person, "heart_rate", None, 10) == []


def test_trends_flag_a_metric_that_left_its_usual_level(tmp_path):
    from local_health.core import trends

    store = Store(tmp_path / "h.db")
    p = store.add_person("A")
    now = datetime(2026, 3, 1, 12, tzinfo=UTC)

    def weights(values, gap):
        return [
            Measurement(
                id=f"w{i}",
                metric="weight",
                value=v,
                measured_at=now - gap * (len(values) - i),
                source="withings",
                person_id=p,
            )
            for i, v in enumerate(values)
        ]

    # Weigh-ins every few days: what counts is the number of readings, not their dates.
    store.add_measurements(
        weights([80.0, 80.4, 79.8, 80.2, 80.1, 79.9, 80.3, 77.9, 77.6, 77.4], timedelta(days=3))
    )
    # Resting heart rate a day each, steady: no trend.
    store.add_measurements(
        [
            Measurement(
                id=f"r{d}",
                metric="resting_heart_rate",
                value=60 + d % 2,
                measured_at=now - timedelta(days=d),
                source="google_health",
                person_id=p,
                extra={"daily": True},
            )
            for d in range(12)
        ]
    )
    # Heart rate samples a day each, the last three days higher.
    hr = store.series_id(p, "heart_rate", "apple_health/Watch")
    store.add_samples(
        hr,
        [
            (now - timedelta(days=d, hours=h), 70 + (d % 3) + (15 if d < 4 else 0))
            for d in range(11)
            for h in (1, 5)
        ],
    )
    # Today is not over: heart rate counts the three days before it.
    assert {t["metric"]: t["direction"] for t in store.trends(p, now)} == {"weight": -1, "heart_rate": 1}

    # Too few readings, or none lately: nothing.
    assert store.trends(p, now + timedelta(days=trends.FRESH_DAYS + 1)) == []
    assert trends.change([1.0] * 9) == 0
    # One odd value among the last three is not a trend.
    assert trends.change([5, 6, 5, 6, 5, 6, 5, 9, 5, 9]) == 0


def test_a_trend_follows_spot_readings_after_a_dense_series_stops(tmp_path):
    store = Store(tmp_path / "h.db")
    p = store.add_person("A")
    now = datetime(2026, 12, 14, 12, tzinfo=UTC)
    # An imported HRV series until ten days ago, then one sensor reading a day, lower.
    hrv = store.series_id(p, "hrv_rmssd", "google_takeout/Google Health App")
    store.add_samples(hrv, [(now - timedelta(days=d, hours=6), 30 + d % 2) for d in range(4, 11)])
    store.add_measurements(
        [
            Measurement(
                id=f"h{d}",
                metric="hrv_rmssd",
                value=15,
                measured_at=now - timedelta(days=d, hours=6),
                source="google_health",
                person_id=p,
            )
            for d in range(1, 4)
        ]
    )
    assert store.trends(p, now) == [{"metric": "hrv_rmssd", "direction": -1}]


def test_a_day_gives_the_mean_of_its_dense_series(tmp_path):
    store = Store(tmp_path / "h.db")
    p = store.add_person("A")
    day = datetime(2026, 12, 8, tzinfo=UTC)
    hrv = store.series_id(p, "hrv_rmssd", "google_takeout/Google Health App")
    store.add_samples(
        hrv, [(day + timedelta(hours=2), 20), (day + timedelta(hours=3), 30), (day + timedelta(days=1), 90)]
    )
    store.add_samples(store.series_id(p, "steps", "band"), [(day + timedelta(hours=2), 100, 60_000)])
    last = (day + timedelta(hours=3)).timestamp() * 1000
    assert store.dense_day(p, day, day + timedelta(days=1)) == {"hrv_rmssd": [last, 25.0]}


def test_body_profile_is_kept_on_the_person(store):
    person = store.add_person("Cédric")
    store.set_body(person, 172, "1986-12-31", "male")
    (row,) = store.persons()
    assert (row["height"], row["birth_date"], row["sex"]) == (172, "1986-12-31", "male")
    with pytest.raises(KeyError):
        store.set_body("nobody", 160, None, None)


def test_hour_summary_feeds_device_statistics(store):
    person = store.add_person("Cédric")
    store.add_measurements([reading(0, 120, person), reading(10, 140, person), reading(70, 200, person)])
    assert store.hour_summary(person, "blood_pressure_systolic", T0) == {
        "count": 2,
        "mean": 130,
        "min": 120,
        "max": 140,
    }
    assert store.hour_summary(person, "pulse", T0) is None


def test_every_store_method_the_integration_calls_exists():
    import pathlib
    import re

    package = pathlib.Path(__file__).parents[1] / "custom_components/local_health"
    called = {m for f in package.rglob("*.py") for m in re.findall(r"\bstore\.([a-z]\w*)", f.read_text())}
    assert called and not {m for m in called if not hasattr(Store, m)}


def test_origins_count_each_source(store):
    person = store.add_person("Léa")
    store.add_measurements([reading(0, 120, person), reading(1, 130, person)])
    origins = store.origins(person, ["blood_pressure_systolic"])
    assert [(o["origin"], o["count"]) for o in origins] == [("braun", 2)]


def test_a_guest_is_renamed(store):
    person = store.add_person("Invité")
    store.rename_person(person, "Léa")
    assert store.persons()[0]["name"] == "Léa"
    with pytest.raises(KeyError):
        store.rename_person("nobody", "X")


def _session(person, day, minutes, metric="sleep_session"):
    from zoneinfo import ZoneInfo

    tz = ZoneInfo("Europe/Paris")
    at = datetime.fromisoformat(day).replace(tzinfo=tz)
    return Measurement(
        id=f"sensor.sleep@{day}",
        metric=metric,
        value=minutes,
        measured_at=at,
        source="google_health",
        person_id=person,
        extra={"entity_id": "sensor.sleep"},
    )


def test_a_day_of_sleep_sums_its_sessions_without_counting_one_twice(store):
    person = store.add_person("Cédric")
    night, nap = "2026-12-15T23:36:00+00:00", "2026-12-16T16:12:00+00:00"
    # Synced while still asleep, then complete: the session replaces itself.
    assert store.put_session(_session(person, "2026-12-16", 300), night)
    assert store.put_session(_session(person, "2026-12-16", 471), night)
    assert store.put_session(_session(person, "2026-12-16", 22), nap)
    # A restart shows the last session again: nothing changes.
    assert not store.put_session(_session(person, "2026-12-16", 22), nap)
    assert store.last_value(person, "sleep_session") == 493


def test_a_session_synced_before_midnight_moves_to_the_day_it_ends(store):
    person = store.add_person("Cédric")
    start = "2026-12-17T21:54:00+00:00"
    store.put_session(_session(person, "2026-12-17", 20), start)
    store.put_session(_session(person, "2026-12-18", 610), start)
    rows = store._db.execute("SELECT id, value FROM measurements").fetchall()
    assert [tuple(r) for r in rows] == [("sensor.sleep@2026-12-18", 610)]


def test_a_row_from_before_sessions_is_replaced_by_the_first_session(store):
    person = store.add_person("Cédric")
    store.put_daily(_session(person, "2026-12-16", 15))
    store.put_session(_session(person, "2026-12-16", 471), "2026-12-15T23:36:00+00:00")
    store.put_session(_session(person, "2026-12-16", 22), "2026-12-16T16:12:00+00:00")
    assert store.last_value(person, "sleep_session") == 493
