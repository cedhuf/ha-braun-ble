from ha_braun_ble.hourly import add_reading


def test_mean_stays_exact_from_the_third_reading():
    tally, row = add_reading(None, None, 120)
    tally, row = add_reading(tally, row, 130)
    tally, row = add_reading(tally, row, 140)
    assert tally == [3, 390]
    assert row == {"mean": 130, "min": 120, "max": 140}


def test_hour_written_before_tallies_counts_as_one_reading():
    tally, row = add_reading(None, {"mean": 36.6, "min": 36.6, "max": 36.6}, 37.0)
    assert tally[0] == 2
    assert row["min"] == 36.6 and row["max"] == 37.0
    assert abs(row["mean"] - 36.8) < 1e-9
