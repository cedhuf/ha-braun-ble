"""Dense series: lossless hourly blocks and their minute and hour rollups.

A block holds every sample of one series for one hour, as (timestamp in ms,
integer value at the metric's scale) pairs. Encoding: version byte, then zlib of
count, first timestamp, timestamp deltas and values as little-endian int32.
"""

from __future__ import annotations

from array import array
import struct
import sys
import zlib

HOUR_MS = 3_600_000
MINUTE_MS = 60_000
# Minute means are kept only for hours denser than this; sparser hours are cheaper read raw.
DENSE_HOUR = 120
_VERSION = 1

Sample = tuple[int, int]


def to_raw(value: float, scale: int) -> int:
    """Convert a value to its stored integer, refusing any value finer than the scale."""
    raw = round(value * scale)
    if abs(raw - value * scale) > 1e-6:
        raise ValueError(f"{value} is finer than the series resolution 1/{scale}")
    return raw


def encode(samples: list[Sample]) -> bytes:
    """Encode samples sorted by (timestamp, value)."""
    if not samples:
        raise ValueError("empty block")
    times = array("i", (b[0] - a[0] for a, b in zip(samples, samples[1:])))
    values = array("i", (v for _, v in samples))
    if sys.byteorder != "little":
        times.byteswap()
        values.byteswap()
    body = struct.pack("<Iq", len(samples), samples[0][0]) + times.tobytes() + values.tobytes()
    return bytes([_VERSION]) + zlib.compress(body, 6)


def decode(data: bytes) -> list[Sample]:
    if data[0] != _VERSION:
        raise ValueError(f"unknown block version {data[0]}")
    body = zlib.decompress(data[1:])
    count, start = struct.unpack_from("<Iq", body)
    offset = struct.calcsize("<Iq")
    deltas = array("i", body[offset : offset + 4 * (count - 1)])
    values = array("i", body[offset + 4 * (count - 1) :])
    if sys.byteorder != "little":
        deltas.byteswap()
        values.byteswap()
    times = [start]
    for delta in deltas:
        times.append(times[-1] + delta)
    return list(zip(times, values))


def merge(existing: list[Sample], new: list[Sample]) -> list[Sample]:
    """Union of both sample sets: a repeated sample is kept once, nothing is dropped."""
    return sorted(set(existing) | set(new))


def rollups(samples: list[Sample], bucket_ms: int, scale: int) -> list[tuple[int, int, float, float, float]]:
    """(bucket start, count, mean, min, max) per bucket, in the metric's unit."""
    buckets: dict[int, list[int]] = {}
    for ts, raw in samples:
        buckets.setdefault(ts - ts % bucket_ms, []).append(raw)
    return [
        (start, len(raws), sum(raws) / len(raws) / scale, min(raws) / scale, max(raws) / scale)
        for start, raws in sorted(buckets.items())
    ]
