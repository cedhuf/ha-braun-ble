from datetime import UTC, datetime, timedelta

from local_health.core.model import Measurement
from local_health.core.store import Store

AT = datetime(2026, 1, 5, 7, 30, tzinfo=UTC)


def weight(id_, value, at, source, app=None, person=None):
    return Measurement(
        id=id_,
        metric="weight",
        value=value,
        measured_at=at,
        source=source,
        person_id=person,
        extra={"app": app} if app else {},
    )


def test_a_copy_is_not_stored_and_unique_history_stays(tmp_path):
    store = Store(tmp_path / "h.db")
    p = store.add_person("A")
    added = store.add_measurements(
        [
            weight("w1", 60.2, AT, "withings", person=p),
            # The same weighing relayed by Apple Health a minute later: a copy.
            weight("a1", 60.21, AT + timedelta(minutes=1), "apple_health", "Withings", p),
            # Only in Apple Health: older than the Withings integration, kept.
            weight("a0", 61.0, AT - timedelta(days=400), "apple_health", "Withings", p),
            # Same time, different value: not the same reading.
            weight("a2", 70.0, AT, "apple_health", "Other", p),
        ]
    )
    assert {m.id for m in added} == {"w1", "a0", "a2"}
    # A reimport does not bring the copy back.
    assert (
        store.add_measurements(
            [weight("a1", 60.21, AT + timedelta(minutes=1), "apple_health", "Withings", p)]
        )
        == []
    )
    left = {m.id for m in store.measurements(p, "weight", AT - timedelta(days=500), AT + timedelta(days=1))}
    assert left == {"w1", "a0", "a2"}


def test_daily_values_of_two_origins_compete_and_both_stay(tmp_path):
    store = Store(tmp_path / "h.db")
    p = store.add_person("A")
    for id_, source, value in (("s-apple", "apple_health", 8000), ("s-withings", "withings", 8000)):
        store.put_daily(
            Measurement(id=id_, metric="steps", value=value, measured_at=AT, source=source, person_id=p)
        )
    assert len(store.measurements(p, "steps", AT - timedelta(days=1), AT + timedelta(days=1))) == 2


def test_copies_stored_before_are_dropped_once(tmp_path):
    store = Store(tmp_path / "h.db")
    p = store.add_person("A")
    for id_, source, app, received in (("w1", "withings", None, 1), ("a1", "apple_health", "Withings", 2)):
        store._db.execute(
            "INSERT INTO measurements VALUES (?, ?, 'weight', 60.2, 'kg', ?, ?, ?, NULL, NULL, ?)",
            (id_, p, int(AT.timestamp() * 1000), received, source, f'{{"app": "{app}"}}' if app else None),
        )
    assert store.drop_copies() == 1
    left = {m.id for m in store.measurements(p, "weight", AT - timedelta(days=1), AT + timedelta(days=1))}
    assert left == {"w1"}


def test_same_device_through_two_paths_keeps_the_fuller_hour(tmp_path):
    store = Store(tmp_path / "h.db")
    p = store.add_person("A")
    store.set_source("google_health", "Fitbit Air", "device")
    store.set_source("apple_health/Google Health/Fitbit Air", "Fitbit Air", "device")
    coarse = store.series_id(p, "heart_rate", "google_health")
    fine = store.series_id(p, "heart_rate", "apple_health/Google Health/Fitbit Air")
    other = store.series_id(p, "heart_rate", "apple_health/Watch/Watch")
    store.add_samples(coarse, [(AT, 60)])
    store.add_samples(other, [(AT, 70)])
    store.add_samples(fine, [(AT + timedelta(minutes=i), 60) for i in range(10)])
    window = (AT - timedelta(hours=1), AT + timedelta(hours=1))
    assert store.samples(coarse, *window) == []
    assert len(store.samples(fine, *window)) == 10
    # Another device in the same hour competes: it stays.
    assert store.samples(other, *window) == [(AT, 70)]
    # The coarser copy arriving later is not written over the fuller one.
    store.add_samples(coarse, [(AT + timedelta(minutes=5), 61)])
    assert store.samples(coarse, *window) == []


def test_minute_means_only_for_dense_hours(tmp_path):
    store = Store(tmp_path / "h.db")
    p = store.add_person("A")
    sparse = store.series_id(p, "heart_rate", "apple_health")
    dense = store.series_id(p, "heart_rate", "band")
    store.add_samples(sparse, [(AT + timedelta(minutes=5 * i), 60) for i in range(12)])
    store.add_samples(dense, [(AT + timedelta(seconds=i), 60) for i in range(600)])
    assert store.rollups(sparse, "minute", AT, AT + timedelta(hours=2)) == []
    assert len(store.rollups(dense, "minute", AT, AT + timedelta(hours=2))) == 10
    assert len(store.rollups(sparse, "hour", AT - timedelta(hours=1), AT + timedelta(hours=2))) == 2
