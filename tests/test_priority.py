from datetime import UTC, datetime, timedelta

from local_health.core import priority, sources
from local_health.core.model import Measurement
from local_health.core.store import Store

DAY = datetime(2026, 12, 1, tzinfo=UTC)
MIN = 60_000


def test_a_better_source_takes_the_hours_it_counted_in():
    HOUR = 60 * MIN
    watch = [(0, 10 * MIN, 1000.0)]
    # The phone counted from 0:30 to 1:30: the half outside the watch's hour still counts.
    phone = [(30 * MIN, 90 * MIN, 2000.0), (2 * HOUR, 2 * HOUR + 10 * MIN, 300.0)]
    _, totals = priority.count([watch, phone], HOUR)
    assert totals == [1000.0, 1300.0]
    _, swapped = priority.count([phone, watch], HOUR)
    assert swapped == [2300.0, 0.0]


def test_an_interval_with_nothing_counted_hides_nothing():
    band = [(0, 60 * MIN, 0.0), (60 * MIN, 120 * MIN, 30.0)]
    phone = [(10 * MIN, 20 * MIN, 500.0), (70 * MIN, 80 * MIN, 400.0)]
    # The band's hour with 30 steps hides the phone's 400 in it, as in the Health app.
    _, totals = priority.count([band, phone], 3_600_000)
    assert totals == [30.0, 500.0]


def test_an_instant_counts_unless_covered():
    _, totals = priority.count(
        [[(0, 10 * MIN, 5.0)], [(5 * MIN, 5 * MIN, 1.0), (70 * MIN, 70 * MIN, 1.0)]], MIN
    )
    assert totals == [5.0, 1.0]


def test_rank_by_order_then_kind():
    described = {
        "a/Phone/iPhone": ("Apple iPhone", sources.PHONE),
        "b": ("Fitbit", sources.DEVICE),
        "c": ("Notes", sources.APP),
    }
    rank = priority.ranker({}, "steps", described.__getitem__)
    assert sorted(described, key=rank) == ["b", "a/Phone/iPhone", "c"]
    rank = priority.ranker({"*": ["Notes"], "steps": ["Apple iPhone"]}, "steps", described.__getitem__)
    assert sorted(described, key=rank) == ["a/Phone/iPhone", "c", "b"]


def test_steps_are_counted_once_and_the_order_can_change(tmp_path):
    store = Store(tmp_path / "h.db")
    p = store.add_person("A")
    store.set_source("apple_health/W/Watch", "Apple Watch", sources.DEVICE)
    store.set_source("apple_health/P/iPhone", "Apple iPhone", sources.PHONE)
    watch = store.series_id(p, "steps", "apple_health/W/Watch")
    phone = store.series_id(p, "steps", "apple_health/P/iPhone")
    store.add_samples(watch, [(DAY + timedelta(hours=9), 1000, 10 * MIN)])
    # The phone counted the same hour, and one more.
    store.add_samples(
        phone, [(DAY + timedelta(hours=9), 800, 20 * MIN), (DAY + timedelta(hours=11), 300, 5 * MIN)]
    )
    store.refresh_totals(p, "steps")
    # Watch first: its 1000, then the phone's hour the watch did not count in.
    assert store.points(p, ["steps"], None)["steps"] == [[int(DAY.timestamp() * 1000), 1300.0]]
    store.set_order(p, {"steps": ["Apple iPhone"]})
    assert store.points(p, ["steps"], None)["steps"][0][1] == 1100.0


def test_a_daily_value_shows_once_from_the_best_source(tmp_path):
    store = Store(tmp_path / "h.db")
    p = store.add_person("A")
    store.set_source("withings", "Withings Sleep", sources.DEVICE)
    store.set_source("apple_health/Pillow", "Pillow", sources.APP)
    for id_, source, extra, value in (
        ("s1", "apple_health", {"daily": True, "app": "Pillow"}, 420),
        ("s2", "withings", {}, 400),
    ):
        store.put_daily(
            Measurement(
                id=id_,
                metric="sleep_session",
                value=value,
                measured_at=DAY,
                source=source,
                person_id=p,
                extra=extra,
            )
        )
    assert store.points(p, ["sleep_session"], None)["sleep_session"] == [[int(DAY.timestamp() * 1000), 400]]
    store.set_order(p, {"*": ["Pillow"]})
    assert store.points(p, ["sleep_session"], None)["sleep_session"][0][1] == 420
    # A day counter without samples keeps its daily row.
    store.put_daily(
        Measurement(id="d", metric="steps", value=5000, measured_at=DAY, source="withings", person_id=p)
    )
    assert store.points(p, ["steps"], None)["steps"] == [[int(DAY.timestamp() * 1000), 5000]]


def test_heart_rate_takes_the_best_source_each_hour(tmp_path):
    store = Store(tmp_path / "h.db")
    p = store.add_person("A")
    store.set_source("band", "Band", sources.DEVICE)
    store.set_source("apple_health/X", "X", sources.APP)
    band = store.series_id(p, "heart_rate", "band")
    app = store.series_id(p, "heart_rate", "apple_health/X")
    store.add_samples(band, [(DAY + timedelta(hours=1), 60)])
    store.add_samples(app, [(DAY + timedelta(hours=1, minutes=1), 90), (DAY + timedelta(hours=2), 80)])
    hours = store.hours(p, "heart_rate", None, 10)
    assert [(h["mean"], h["sources"]) for h in hours] == [(80, ["apple_health/X"]), (60, ["band"])]


def test_conflicts_list_what_several_sources_measured_together(tmp_path):
    store = Store(tmp_path / "h.db")
    p = store.add_person("A")
    store.set_source("apple_health/W/Watch", "Apple Watch", sources.DEVICE)
    store.set_source("apple_health/P/iPhone", "Apple iPhone", sources.PHONE)
    store.set_source("apple_health/Q/iPhone", "Apple iPhone", sources.PHONE)
    store.add_samples(store.series_id(p, "steps", "apple_health/W/Watch"), [(DAY, 10, MIN)])
    store.add_samples(store.series_id(p, "steps", "apple_health/P/iPhone"), [(DAY, 20, MIN)])
    store.add_samples(store.series_id(p, "floors", "apple_health/P/iPhone"), [(DAY, 1, MIN)])
    store.add_samples(store.series_id(p, "floors", "apple_health/Q/iPhone"), [(DAY, 1, MIN)])
    (steps,) = store.conflicts(p, "steps")
    assert steps["metric"] == "steps" and steps["shared"] == 1 and steps["unit"] == "hour"
    assert [f["family"] for f in steps["families"]] == ["Apple Watch", "Apple iPhone"]
    store.set_order(p, {"steps": ["Apple iPhone"]})
    assert [f["family"] for f in store.conflicts(p, "steps")[0]["families"]] == [
        "Apple iPhone",
        "Apple Watch",
    ]
    # The same family twice is no conflict.
    assert store.conflicts(p, "floors") == []
    assert [(m["metric"], [f["family"] for f in m["families"]]) for m in store.ranked_sources(p)] == [
        ("steps", ["Apple iPhone", "Apple Watch"])
    ]


def test_deleting_a_source_of_one_metric_keeps_the_rest(tmp_path):
    store = Store(tmp_path / "h.db")
    p = store.add_person("A")
    watch = store.series_id(p, "steps", "apple_health/W/Watch")
    phone = store.series_id(p, "steps", "apple_health/P/iPhone")
    store.add_samples(watch, [(DAY, 10, MIN)])
    store.add_samples(phone, [(DAY, 20, MIN), (DAY + timedelta(hours=1), 5, MIN)])
    store.add_samples(store.series_id(p, "distance", "apple_health/P/iPhone"), [(DAY, 1, MIN)])
    store.add_measurements(
        [
            Measurement(
                id="d",
                metric="steps",
                value=300,
                measured_at=DAY,
                source="apple_health",
                person_id=p,
                extra={"daily": True, "app": "P"},
            )
        ]
    )
    assert store.delete_source(p, "steps", ["apple_health/P/iPhone", "apple_health/P"]) == {
        "readings": 1,
        "hours": 2,
        "nights": 0,
    }
    assert [m["metric"] for m in store.ranked_sources(p)] == []
    assert store.points(p, ["steps"], None)["steps"][0][1] == 10
    assert store.hours(p, "distance", None, 10)


def test_deleting_a_sleep_source_takes_its_stage_minutes(tmp_path):
    store = Store(tmp_path / "h.db")
    p = store.add_person("A")
    store.add_measurements(
        [
            Measurement(
                id=metric,
                metric=metric,
                value=60,
                measured_at=DAY,
                source="google_health",
                person_id=p,
                extra={"daily": True},
            )
            for metric in ("sleep_session", "sleep_deep", "sleep_rem", "resting_heart_rate")
        ]
    )
    assert store.delete_source(p, "sleep_session", ["google_health"])["readings"] == 3
    assert list(store.points(p, ["resting_heart_rate"], None)["resting_heart_rate"])


def test_resting_heart_rate_shows_once_a_day(tmp_path):
    store = Store(tmp_path / "h.db")
    p = store.add_person("A")
    store.set_source("fitbit", "Fitbit", sources.DEVICE)
    store.set_source("apple_health/Watch/Watch", "Apple Watch", sources.DEVICE)
    store.set_order(p, {"*": ["Apple Watch"]})
    for id_, source, extra, value in (
        ("a", "apple_health", {"app": "Watch", "device": "Watch"}, 55),
        ("f", "fitbit", {}, 58),
    ):
        store.add_measurements(
            [
                Measurement(
                    id=id_,
                    metric="resting_heart_rate",
                    value=value,
                    measured_at=DAY,
                    source=source,
                    person_id=p,
                    extra=extra,
                )
            ]
        )
    assert store.points(p, ["resting_heart_rate"], None)["resting_heart_rate"] == [
        [int(DAY.timestamp() * 1000), 55]
    ]


def test_running_total_correction_is_not_a_reset():
    # 5000, corrected down to 4990, then 5100: a reset only when the total falls under half.
    samples = [(1000, 5000.0, 0), (2000, 4990.0, 0), (3000, 5100.0, 0), (4000, 30.0, 0)]
    assert [a for _, _, a in priority.spans(samples, 0, True)] == [5000.0, 0.0, 110.0, 30.0]


def test_a_source_changed_after_a_lookup_is_seen(tmp_path):
    store = Store(tmp_path / "health.db")
    before = store.source("band")
    store.set_source("band", "Band", sources.DEVICE)
    assert before != store.source("band") == ("Band", sources.DEVICE)
    store.put_sources({"ring": ("Ring", sources.DEVICE)})
    assert store.source("ring") == ("Ring", sources.DEVICE)
