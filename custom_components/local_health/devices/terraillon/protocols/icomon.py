"""ICOMON general V2 scale protocol (Terraillon Color Connect).

Frames, both ways: `[package u8][payload length u16][frame index u8][chunk][cks]`, chunks of
MTU - 5 bytes, `cks = sum(chunk) & 0x1F` (unit kg), integers big-endian. The scale announces
itself with `AA`, keeps weighings made offline and sends them as `A5`, a live one as `A7`;
each is sent again until acknowledged with `B0`. `C0` sets the clock and `C1` the users the
scale recognises by weight. Never write to the DFU service the scale also exposes.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, date, datetime, tzinfo
import logging
import struct
from typing import TYPE_CHECKING, Any

from bleak import BleakClient

from ...gatt import async_read_identity

if TYPE_CHECKING:
    from ...device import Device

_LOGGER = logging.getLogger(__name__)

SERVICE_UUID = "0000ffb0-0000-1000-8000-00805f9b34fb"
WRITE_UUID = "0000ffb1-0000-1000-8000-00805f9b34fb"
LIVE_UUID = "0000ffb2-0000-1000-8000-00805f9b34fb"
RECORDS_UUID = "0000ffb3-0000-1000-8000-00805f9b34fb"

DEVICE_INFO = 0xAA
HISTORY_RECORD = 0xA5
LIVE_RECORD = 0xA7
ACK = 0xB0
CURRENT_USER = 0xC0
USER_LIST = 0xC1
MAX_USERS = 8
# Impedance and heart rate measured for every user.
USER_FLAGS = 0x05
# Before its clock is set the scale counts seconds since power-up.
CLOCK_SET_AFTER = 1_600_000_000
# The live stream stops when the screen turns off; the session ends after this much silence.
QUIET_TIMEOUT = 10
SESSION_TIMEOUT = 300


@dataclass(frozen=True)
class ScaleUser:
    """One person as the scale knows them."""

    user_id: int
    name: str
    height: int
    birth_date: date
    male: bool
    weight: float


def frames(package: int, payload: bytes, chunk: int) -> list[bytes]:
    """Split a payload into V2 frames."""
    out = []
    for index, start in enumerate(range(0, len(payload), chunk)):
        part = payload[start : start + chunk]
        head = struct.pack(">BHB", package, len(payload), index)
        out.append(head + part + bytes([sum(part) & 0x1F]))
    return out


class Reassembler:
    """Join the frames of each package back into its payload."""

    def __init__(self) -> None:
        self._parts: dict[int, bytes] = {}

    def add(self, frame: bytes) -> tuple[int, bytes] | None:
        """Return (package, payload) once the package is complete."""
        if len(frame) < 6:
            return None
        package, length, index = struct.unpack(">BHB", frame[:4])
        part = self._parts.get(package, b"") if index else b""
        part += frame[4:-1]
        if len(part) < length:
            self._parts[package] = part
            return None
        self._parts.pop(package, None)
        return package, part[:length]


def _age(birth_date: date, today: date) -> int:
    years = today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))
    return max(0, years)


def _nickname(name: str) -> bytes:
    raw = name.encode()[:12].decode(errors="ignore").encode()
    return bytes([len(raw)]) + raw


def _user(user: ScaleUser, index: int, today: date) -> bytes:
    age = min(_age(user.birth_date, today), 0x7F) | (0x80 if user.male else 0)
    return struct.pack(
        ">BBHBHHBIBB",
        index,
        user.height,
        round(user.weight * 100),
        age,
        0,
        0,
        USER_FLAGS,
        user.user_id,
        0,
        0,
    )


def current_user(user: ScaleUser, now: datetime) -> bytes:
    """C0: clock, UTC offset in minutes (sign in bit 15) and the current user."""
    offset = int(now.utcoffset().total_seconds()) // 60
    encoded_offset = offset if offset >= 0 else 0x8000 | -offset
    head = struct.pack(">BIH", CURRENT_USER, int(now.timestamp()), encoded_offset)
    return head + _user(user, 1, now.date()) + _nickname(user.name)


def user_list(users: list[ScaleUser], today: date) -> bytes:
    """C1: every user the scale should recognise."""
    body = b"".join(_user(u, i, today) + _nickname(u.name) for i, u in enumerate(users, start=1))
    return bytes([USER_LIST, len(users)]) + body


def impedance_in_tenths(device_info: bytes) -> bool:
    """Whether AA announces impedances in tenths of an ohm (bit 28 of its first field)."""
    return len(device_info) >= 5 and bool(int.from_bytes(device_info[1:5], "big") & (1 << 28))


def parse_record(payload: bytes, tenths: bool = False) -> dict[str, Any]:
    """Parse an A5 or A7 record: time, weight, heart rate, impedances, user."""
    result: dict[str, Any] = {"raw_hex": payload.hex()}
    if len(payload) < 11:
        return result
    when, packed, heart_rate, count = struct.unpack(">IIBB", payload[1:11])
    offset = 11 + 2 * count
    impedances = [
        int.from_bytes(payload[11 + 2 * i : 13 + 2 * i], "big") / (10 if tenths else 1) for i in range(count)
    ]
    user_id = int.from_bytes(payload[offset : offset + 4], "big") if len(payload) >= offset + 4 else 0
    if when >= CLOCK_SET_AFTER:
        measured = datetime.fromtimestamp(when, UTC)
    else:
        # Seconds since power-up tell apart weighings that all land on "now".
        measured = datetime.now(UTC)
        result["sequence"] = when
    result |= {
        "timestamp": measured.replace(microsecond=0).isoformat(),
        "weight": (packed & 0x3FFFF) / 1000,
        "unit": "kg",
    }
    if heart_rate:
        result["heart_rate"] = heart_rate
    if impedances and impedances[0]:
        result["impedance"] = impedances[0]
    if user_id:
        result["user"] = str(user_id)
    return result


def add_bmi(record: dict[str, Any], users: list[ScaleUser]) -> None:
    """Add the BMI of a record whose user is known."""
    user = next((u for u in users if str(u.user_id) == record.get("user")), None)
    if user and record.get("weight"):
        record["bmi"] = round(record["weight"] / (user.height / 100) ** 2, 1)


async def async_scale_users(device: Device) -> list[ScaleUser]:
    """The device's people with a complete body profile, as scale users."""
    persons = {p["id"]: p for p in await device.hass.async_add_executor_job(device.store.persons)}
    users = []
    for person in device.people:
        info = persons.get(person["person_id"])
        if not (
            person.get("device_user")
            and info
            and info.get("height")
            and info.get("birth_date")
            and info.get("sex")
        ):
            continue
        weight = await device.hass.async_add_executor_job(
            device.store.last_value, person["person_id"], "weight"
        )
        users.append(
            ScaleUser(
                user_id=int(person["device_user"]),
                name=person["name"],
                height=round(info["height"]),
                birth_date=date.fromisoformat(info["birth_date"]),
                male=info["sex"] == "male",
                weight=weight or 0,
            )
        )
    return users[:MAX_USERS]


async def async_run_session(device: Device, client: BleakClient, disconnected: asyncio.Event) -> None:
    """Set the clock and users, then hand over and acknowledge every record until the scale sleeps."""
    payloads: asyncio.Queue[tuple[int, bytes] | None] = asyncio.Queue()
    reassembler = Reassembler()
    watcher = asyncio.create_task(disconnected.wait())
    watcher.add_done_callback(lambda _task: payloads.put_nowait(None))
    chunk = client.mtu_size - 5
    package = 0
    tenths = False
    users = await async_scale_users(device)
    time_zone: tzinfo = device.time_zone

    def received(_char: Any, data: bytearray) -> None:
        if done := reassembler.add(bytes(data)):
            payloads.put_nowait(done)

    async def send(payload: bytes) -> None:
        nonlocal package
        for frame in frames(package, payload, chunk):
            await client.write_gatt_char(WRITE_UUID, frame, response=True)
        package = (package + 1) & 0xFF

    try:
        await client.start_notify(LIVE_UUID, received)
        await client.start_notify(RECORDS_UUID, received)
        await async_read_identity(device, client)
        loop = asyncio.get_running_loop()
        deadline = loop.time() + SESSION_TIMEOUT
        while True:
            try:
                item = await asyncio.wait_for(payloads.get(), QUIET_TIMEOUT)
            except TimeoutError:
                break
            if item is None or loop.time() > deadline:
                break
            received_package, payload = item
            command = payload[0]
            if command not in (DEVICE_INFO, HISTORY_RECORD, LIVE_RECORD):
                continue
            await send(bytes([ACK, received_package, 0]))
            if command == DEVICE_INFO:
                tenths = impedance_in_tenths(payload)
                if len(payload) > 6:
                    device.data["battery"] = payload[6]
                if users:
                    await send(current_user(users[0], datetime.now(time_zone)))
                    await send(user_list(users, datetime.now(time_zone).date()))
                continue
            record = parse_record(payload, tenths)
            add_bmi(record, users)
            await device.async_add_record(record)
            await device.async_synced()
        await device.async_synced()
    finally:
        watcher.cancel()
