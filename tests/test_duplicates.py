from datetime import UTC, datetime, timedelta

from local_health.core.model import Measurement
from local_health.core.store import Store

AT = datetime(2026, 1, 5, 7, 30, tzinfo=UTC)


def weight(id_, value, at, source, app=None, person=None):
    return Measurement(
        id=id_, metric="weight", value=value, measured_at=at, source=source, person_id=person,
        extra={"app": app} if app else {},
    )


def test_find_and_settle_keeps_unique_history(tmp_path):
    store = Store(tmp_path / "h.db")
    p = store.add_person("A")
    store.add_measurements(
        [
            weight("w1", 60.2, AT, "withings", person=p),
            weight("a1", 60.21, AT + timedelta(minutes=1), "apple_health", "Withings", p),
            # Only in Apple Health: older than the Withings integration, kept.
            weight("a0", 61.0, AT - timedelta(days=400), "apple_health", "Withings", p),
            # Same time, different value: not the same reading.
            weight("a2", 70.0, AT, "apple_health", "Other", p),
        ]
    )
    [group] = store.duplicates()
    assert (group.origin_a, group.origin_b, len(group.pairs)) == ("apple_health/Withings", "withings", 1)

    assert store.settle(p, "weight", "withings", "apple_health/Withings", "withings") == 1
    assert store.duplicates() == []
    left = {m.id for m in store.measurements(p, "weight", AT - timedelta(days=500), AT + timedelta(days=1))}
    assert left == {"w1", "a0", "a2"}

    # A reimport does not bring the copy back, and a later Withings reading replaces an Apple one.
    store.add_measurements([weight("a1", 60.21, AT + timedelta(minutes=1), "apple_health", "Withings", p)])
    later = AT + timedelta(days=2)
    store.add_measurements([weight("a3", 59.9, later, "apple_health", "Withings", p)])
    store.add_measurements([weight("w3", 59.9, later, "withings", person=p)])
    left = {m.id for m in store.measurements(p, "weight", AT - timedelta(days=500), AT + timedelta(days=3))}
    assert left == {"w1", "a0", "a2", "w3"}


def test_daily_duplicates_by_local_day_and_keep_both(tmp_path):
    store = Store(tmp_path / "h.db")
    p = store.add_person("A")
    for id_, source, at, value in (
        ("s-apple", "apple_health", datetime(2026, 1, 4, 23, tzinfo=UTC), 8000),
        ("s-withings", "withings", datetime(2026, 1, 5, 21, tzinfo=UTC), 7900),
    ):
        store.put_daily(
            Measurement(id=id_, metric="steps", value=value, measured_at=at, source=source, person_id=p)
        )
    # In UTC these are two days apart from midnight; in Paris both are 5 January.
    assert store.duplicates() == []
    from zoneinfo import ZoneInfo

    paris = Store(tmp_path / "h.db", ZoneInfo("Europe/Paris"))
    [group] = paris.duplicates()
    assert group.metric == "steps"
    paris.settle(p, "steps", group.origin_a, group.origin_b, None)
    assert paris.duplicates() == []
    week = (datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 1, 9, tzinfo=UTC))
    assert len(paris.measurements(p, "steps", *week)) == 2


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
