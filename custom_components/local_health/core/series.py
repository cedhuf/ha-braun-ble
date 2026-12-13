"""Dense series: lossless hourly blocks and their minute and hour rollups.

A block holds every sample of one series for one hour, as (timestamp in ms,
integer value at the metric's scale) pairs. Encoding: version byte, then zlib of
count, first timestamp, timestamp deltas and values as little-endian int32.
Version 2 adds each sample's duration in ms (an amount counted over an interval,
such as steps), also int32; a block whose samples are all instants stays version 1.
"""

from __future__ import annotations

from array import array
from datetime import UTC, datetime
import struct
import sys
import zlib

HOUR_MS = 3_600_000
MINUTE_MS = 60_000
# Minute means are kept only for hours denser than this; sparser hours are cheaper read raw.
DENSE_HOUR = 120
_VERSION = 1
_SPANS = 2

Sample = tuple[int, int]
# (timestamp in ms, raw value, duration in ms, 0 for an instant)
Span = tuple[int, int, int]


def to_raw(value: float, scale: int) -> int:
    """Convert a value to its stored integer, refusing any value finer than the scale."""
    raw = round(value * scale)
    if abs(raw - value * scale) > 1e-6:
        raise ValueError(f"{value} is finer than the series resolution 1/{scale}")
    return raw


def encode(samples: list[Sample] | list[Span]) -> bytes:
    """Encode samples sorted by (timestamp, value), with their durations if any is not 0."""
    if not samples:
        raise ValueError("empty block")
    arrays = [
        array("i", (b[0] - a[0] for a, b in zip(samples, samples[1:]))),
        array("i", (s[1] for s in samples)),
    ]
    spans = any(len(s) > 2 and s[2] for s in samples)
    if spans:
        arrays.append(array("i", (s[2] for s in samples)))
    if sys.byteorder != "little":
        for a in arrays:
            a.byteswap()
    body = struct.pack("<Iq", len(samples), samples[0][0]) + b"".join(a.tobytes() for a in arrays)
    return bytes([_SPANS if spans else _VERSION]) + zlib.compress(body, 6)


def decode_spans(data: bytes) -> list[Span]:
    if data[0] not in (_VERSION, _SPANS):
        raise ValueError(f"unknown block version {data[0]}")
    body = zlib.decompress(data[1:])
    count, start = struct.unpack_from("<Iq", body)
    offset = struct.calcsize("<Iq")
    deltas = array("i", body[offset : offset + 4 * (count - 1)])
    offset += 4 * (count - 1)
    values = array("i", body[offset : offset + 4 * count])
    durations = array("i", body[offset + 4 * count :]) if data[0] == _SPANS else array("i", bytes(4 * count))
    if sys.byteorder != "little":
        for a in (deltas, values, durations):
            a.byteswap()
    times = [start]
    for delta in deltas:
        times.append(times[-1] + delta)
    return list(zip(times, values, durations))


def decode(data: bytes) -> list[Sample]:
    """(timestamp, value) of every sample, durations left out."""
    return [(ms, raw) for ms, raw, _ in decode_spans(data)]


def merge(existing: list[Span] | list[Sample], new: list[Span] | list[Sample]) -> list[Span]:
    """Union of both sample sets: a repeated sample is kept once, nothing is dropped. The same
    (timestamp, value) seen with and without a duration keeps the duration."""
    kept: dict[tuple[int, int], int] = {}
    for ms, raw, *duration in (*existing, *new):
        kept[ms, raw] = max(kept.get((ms, raw), 0), duration[0] if duration else 0)
    return [(ms, raw, duration) for (ms, raw), duration in sorted(kept.items())]


def rollups(
    samples: list[Sample] | list[Span], bucket_ms: int, scale: int
) -> list[tuple[int, int, float, float, float]]:
    """(bucket start, count, mean, min, max) per bucket, in the metric's unit."""
    buckets: dict[int, list[int]] = {}
    for ts, raw, *_ in samples:
        buckets.setdefault(ts - ts % bucket_ms, []).append(raw)
    return [
        (start, len(raws), sum(raws) / len(raws) / scale, min(raws) / scale, max(raws) / scale)
        for start, raws in sorted(buckets.items())
    ]


def to_ms(moment: datetime) -> int:
    return round(moment.timestamp() * 1000)


def from_ms(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, UTC)
