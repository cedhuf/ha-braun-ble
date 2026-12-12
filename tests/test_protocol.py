from datetime import UTC, datetime
import os
from zoneinfo import ZoneInfo

import pytest
from cryptography.exceptions import InvalidTag

from local_health.devices.braun.protocols.kaz_crypto import (
    compute_challenge_response,
    decrypt_frame,
    derive_recovery_key,
    encrypt_frame,
)
from local_health.devices.braun.protocols.exactfit import parse_record as parse_exactfit_record
from local_health.devices.braun.protocols.thermoscan import parse_record as parse_thermoscan_record


def test_recovery_key_places_digits_as_raw_bytes():
    key = derive_recovery_key("123456")
    assert key == b"I'm S\x01\x02ry\x03\x04ave\x05\x06"
    assert derive_recovery_key("123456", as_ascii=True) == b"I'm S12ry34ave56"


@pytest.mark.parametrize("pin", ["12345", "12a456", ""])
def test_recovery_key_rejects_bad_pin(pin):
    with pytest.raises(ValueError):
        derive_recovery_key(pin)


def test_pairing_keys_decrypt_with_pin_only():
    iv = os.urandom(12)
    keys = os.urandom(32)
    frame = encrypt_frame(keys, derive_recovery_key("482913"), iv, counter=0)

    assert len(frame) == 49
    assert decrypt_frame(frame, derive_recovery_key("482913"), iv) == keys
    with pytest.raises(InvalidTag):
        decrypt_frame(frame, derive_recovery_key("482914"), iv)


def test_frame_counter_is_authenticated():
    key, iv = os.urandom(16), os.urandom(12)
    frame = bytearray(encrypt_frame(b"\x05\x00", key, iv, counter=3))
    frame[0] = 4
    with pytest.raises(InvalidTag):
        decrypt_frame(bytes(frame), key, iv)


def test_challenge_response_layout():
    iv = os.urandom(12)
    challenge = os.urandom(17)
    resp = compute_challenge_response(challenge, os.urandom(16), iv)

    assert len(resp) == 17
    assert resp[4:16] == iv
    assert resp[-1:] == b"\x01"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            "000000003f006acb658700014211f5c30b41c80000",
            {
                "sequence": 0x3F,
                "timestamp": "2026-10-11T10:31:35+00:00",
                "temperature": 36.5,
                "ambient_temperature": 25.0,
                "age_profile": "over_36_months",
            },
        ),
        (
            "0200000045006acb697f000142123d710b41c66666",
            {
                "sequence": 0x45,
                "timestamp": "2026-10-11T10:48:31+00:00",
                "temperature": 36.6,
                "ambient_temperature": 24.8,
                "age_profile": "over_36_months",
            },
        ),
    ],
)
def test_parse_captured_ts7_records(raw, expected):
    rec = parse_thermoscan_record(bytes.fromhex(raw))
    assert rec == {"raw_hex": raw, "unit": "°C", **expected}


@pytest.mark.parametrize(
    ("raw", "profile"),
    [
        ("0000000053006acb87160001421328f60941c00000", "0_3_months"),
        ("0000000054006acb871d0001421328f60a41c0cccd", "3_36_months"),
    ],
)
def test_parse_age_profile(raw, profile):
    assert parse_thermoscan_record(bytes.fromhex(raw))["age_profile"] == profile


@pytest.mark.parametrize(
    ("raw", "error"),
    [
        ("0000000018010053618b000141c7999a1f41cb3333", "low"),
        ("000000001d010053696000024238eb852f41cd999a", "high"),
        ("000000001b010053684b0006000000003f41c4cccd", "no_reading"),
    ],
)
def test_parse_reading_errors(raw, error):
    assert parse_thermoscan_record(bytes.fromhex(raw)) == {"raw_hex": raw, "error": error}


def test_parse_applies_clock_drift():
    # Device clock started at zero two months ago: 5457287 s on the device is 2026-11-28 18:00 UTC.
    raw = bytes.fromhex("000000003f0000534587000142123d710b41c66666")
    drift = int(datetime(2026, 11, 28, 18, 0, tzinfo=UTC).timestamp()) - 5457287
    assert parse_thermoscan_record(raw, drift)["timestamp"] == "2026-11-28T18:00:00+00:00"


def test_parse_never_dates_in_the_future():
    raw = bytes.fromhex("000000003f006acb658700014211f5c30b41c80000")
    rec = parse_thermoscan_record(raw, 10**9)
    assert datetime.fromisoformat(rec["timestamp"]) <= datetime.now(UTC)


def test_parse_short_record_keeps_raw_only():
    assert parse_thermoscan_record(b"\x00\x01") == {"raw_hex": "0001"}


PARIS = ZoneInfo("Europe/Paris")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            "1e740049005a00ea070a0b0f0f005b00000100",
            {
                "systolic": 116,
                "diastolic": 73,
                "mean_arterial_pressure": 90,
                "pulse": 91,
                "user": "A",
                "timestamp": "2026-10-11T13:15:00+00:00",
                "body_movement": True,
            },
        ),
        (
            "1e850046005a00ea070a0b0f13005a00010000",
            {
                "systolic": 133,
                "diastolic": 70,
                "mean_arterial_pressure": 90,
                "pulse": 90,
                "user": "B",
                "timestamp": "2026-10-11T13:19:00+00:00",
                "body_movement": False,
            },
        ),
    ],
)
def test_parse_captured_exactfit_records(raw, expected):
    rec = parse_exactfit_record(bytes.fromhex(raw), PARIS)
    assert {key: rec[key] for key in expected} == expected
    assert rec["cuff_too_loose"] is False and rec["irregular_pulse"] is False
