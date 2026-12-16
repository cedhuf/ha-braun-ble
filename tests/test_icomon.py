from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from local_health.devices.terraillon.protocols.icomon import (
    Reassembler,
    ScaleUser,
    add_bmi,
    current_user,
    frames,
    impedance_in_tenths,
    parse_record,
    user_list,
)

# Captured on a Color Connect, 2026-12-16.
LIVE = bytes.fromhex("a76b229b7300010842660102450000000100" + "0000")
OFFLINE = bytes.fromhex("a56b229cb6000108745e01023f0000000100" + "0000")
DEVICE_INFO = bytes.fromhex("aa80711e5a002405040001" + "0000000000" + "00000000" + "00000400")
ME = ScaleUser(1, "Cédric", 172, date(1986, 12, 31), True, 68.85)


def test_frames_carry_length_index_and_checksum():
    assert frames(0x9B, bytes.fromhex("a201000108a600"), 15) == [bytes.fromhex("9b000700a201000108a60012")]


def test_split_frames_join_back():
    joined = Reassembler()
    parts = frames(7, LIVE, 15)
    assert len(parts) == 2
    assert joined.add(parts[0]) is None
    assert joined.add(parts[1]) == (7, LIVE)


def test_live_record():
    record = parse_record(LIVE)
    assert record["timestamp"] == datetime.fromtimestamp(0x6B229B73, UTC).isoformat()
    assert (record["weight"], record["heart_rate"], record["impedance"], record["user"]) == (
        67.65,
        102,
        581,
        "1",
    )
    add_bmi(record, [ME])
    assert record["bmi"] == 22.9


def test_offline_record_without_user_has_no_bmi():
    record = parse_record(OFFLINE[:-7] + bytes(4) + OFFLINE[-3:])
    assert (record["weight"], record["heart_rate"], record["impedance"]) == (67.7, 94, 575)
    assert "user" not in record
    add_bmi(record, [ME])
    assert "bmi" not in record


def test_unset_clock_falls_back_to_now():
    record = parse_record(bytes.fromhex("a7000000100001084200000000000000"))
    assert datetime.fromisoformat(record["timestamp"]) > datetime(2026, 1, 1, tzinfo=UTC)
    assert "heart_rate" not in record and "impedance" not in record and "user" not in record


def test_device_info_announces_whole_ohms():
    assert not impedance_in_tenths(DEVICE_INFO)


def test_users_carry_age_sex_and_nickname():
    now = datetime(2026, 12, 16, 15, 0, tzinfo=ZoneInfo("Europe/Paris"))
    c0 = current_user(ME, now)
    assert c0[:7] == bytes([0xC0]) + int(now.timestamp()).to_bytes(4, "big") + (60).to_bytes(2, "big")
    assert c0[7:23] == bytes.fromhex("01ac1ae5a700000000050000000100" + "00")
    assert c0[23:] == bytes([7]) + "Cédric".encode()
    c1 = user_list([ME], now.date())
    assert c1[:2] == bytes([0xC1, 1]) and c1[2:18] == c0[7:23]


def test_weighings_before_the_clock_is_set_stay_apart():
    first = parse_record(bytes.fromhex("a700000010000108420000" + "00000001" + "000000"))
    second = parse_record(bytes.fromhex("a700000040000108420000" + "00000001" + "000000"))
    assert (first["sequence"], second["sequence"]) == (0x10, 0x40)


def test_a_birth_date_in_the_future_sends_age_zero():
    child = ScaleUser(2, "Bébé", 60, date(2027, 6, 1), False, 6)
    assert user_list([child], date(2026, 12, 16))[6] == 0
