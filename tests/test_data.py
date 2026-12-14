from datetime import UTC, datetime, timedelta

from local_health.core import sources
from local_health.core.model import Measurement
from local_health.core.store import Store

DAY = datetime(2026, 12, 1, tzinfo=UTC)
MIN = 60_000


def _store(tmp_path):
    store = Store(tmp_path / "h.db")
    a, b = store.add_person("A"), store.add_person("B")
    store.set_source("apple_health/W/Watch", "Apple Watch", sources.DEVICE)
    for person in (a, b):
        store.add_measurements(
            [
                Measurement(
                    id=f"w{person}",
                    metric="weight",
                    value=70,
                    measured_at=DAY,
                    source="withings",
                    person_id=person,
                )
            ]
        )
        steps = store.series_id(person, "steps", "apple_health/W/Watch")
        store.add_samples(
            steps, [(DAY + timedelta(hours=9, minutes=m), 100, 5 * MIN) for m in range(0, 60, 10)]
        )
        store.add_samples(steps, [(DAY + timedelta(hours=10, minutes=58), 50, 4 * MIN)])
        store.add_samples(
            store.series_id(person, "heart_rate", "band"),
            [(DAY + timedelta(hours=9, minutes=m), 60 + m) for m in range(60)],
        )
        store.refresh_totals(person, "steps")
    return store, a, b


def test_usage_counts_each_person(tmp_path):
    store, a, b = _store(tmp_path)
    usage = store.usage()
    assert usage["file"] > 0 and usage["compressed_before"] is None
    mine = [p for p in usage["parts"] if p["person_id"] == a]
    assert {p["metric"] for p in mine} == {"weight", "steps", "heart_rate"}
    assert all(p["bytes"] > 0 for p in mine)


def test_delete_a_person_leaves_the_other(tmp_path):
    store, a, b = _store(tmp_path)
    store.delete_person(a)
    assert [p["id"] for p in store.persons()] == [b]
    assert {p["person_id"] for p in store.usage()["parts"]} == {b}
    with store._lock:
        for table in ("series", "measurements", "day_totals"):
            assert (
                store._db.execute(f"SELECT count(*) FROM {table} WHERE person_id = ?", (a,)).fetchone()[0]
                == 0
            )
    store.delete_all()
    assert store.persons() == [] and store.usage()["parts"] == []


def test_compress_keeps_the_day_and_the_hour(tmp_path):
    store, a, _ = _store(tmp_path)
    before = store.points(a, ["steps"], None)["steps"]
    hours = store.hours(a, "heart_rate", None, 10)
    preview = store.compress(DAY + timedelta(days=1))
    assert preview["bytes"] > 0 and store.usage()["compressed_before"] is None
    store.compress(DAY + timedelta(days=1), apply=True)
    assert store.compress(DAY + timedelta(days=1)) == {"bytes": 0, "hours": 0}
    assert store.points(a, ["steps"], None)["steps"] == before == [[int(DAY.timestamp() * 1000), 650.0]]
    assert store.hours(a, "heart_rate", None, 10) == hours
    # A reimport of what was compressed adds nothing back.
    store.add_samples(
        store.series_id(a, "steps", "apple_health/W/Watch"), [(DAY + timedelta(hours=9), 100, 5 * MIN)]
    )
    store.refresh_totals(a, "steps")
    assert store.points(a, ["steps"], None)["steps"][0][1] == 650.0
    store.vacuum()


def test_a_compressed_day_keeps_its_total_when_the_order_changes(tmp_path):
    store, a, _ = _store(tmp_path)
    store.set_source("apple_health/P/iPhone", "Apple iPhone", sources.PHONE)
    store.add_samples(
        store.series_id(a, "steps", "apple_health/P/iPhone"), [(DAY + timedelta(hours=9), 2000, 60 * MIN)]
    )
    store.refresh_totals(a, "steps")
    assert store.points(a, ["steps"], None)["steps"][0][1] == 650.0
    store.compress(DAY + timedelta(days=1), apply=True)
    store.set_order(a, {"steps": ["Apple iPhone"]})
    assert store.points(a, ["steps"], None)["steps"][0][1] == 650.0


def test_restore_a_backup(tmp_path):
    import pytest

    from local_health.core.admin import check_backup, put_restore

    store, a, _ = _store(tmp_path)
    store.copy_to(tmp_path / "backup.db")
    store.delete_all()
    store.close()
    assert check_backup(tmp_path / "backup.db")["persons"] == ["A", "B"]
    (tmp_path / "junk.db").write_bytes(b"not sqlite at all" * 100)
    with pytest.raises(ValueError):
        check_backup(tmp_path / "junk.db")
    assert not put_restore(tmp_path / "h.db")
    (tmp_path / "backup.db").replace(tmp_path / "h.db.restore")
    assert put_restore(tmp_path / "h.db")
    assert [p["name"] for p in Store(tmp_path / "h.db").persons()] == ["A", "B"]
    assert [p["name"] for p in Store(tmp_path / "h.db.bak").persons()] == []
