---
title: "Terraillon Color Connect (FI2319LB-C) support"
sidebar:
  label: "Color Connect scale"
---
**Status: Experimental.** Implemented from the captures below and tested against them;
not yet qualified end to end through Home Assistant on the real device.

## Scope and evidence

| | |
| --- | --- |
| Device | Terraillon Color Connect bathroom scale, made by ICOMON |
| Identity read over BLE | Model `FI2319LB-C`, firmware `A.0.3`, hardware `H.0.1`, manufacturer `ICOMON`; serial number empty |
| Companion app | Terraillon Wellness Coach - MyHealth |
| Device features | Weight, heart rate, impedance (4 electrodes, one frequency), up to 8 users, weighings kept while out of range |
| Captures | 2026-12-16, macOS CoreBluetooth (bleak) next to the scale, and the companion app's protocol library |
| Writes performed | User and clock commands (`C0`, `C1`), acknowledgements (`B0`), one ignored screen setting (`B6`). Nothing on the firmware update service. |

Evidence levels: **Device** (observed, raw bytes below), **Inferred**, **Unconfirmed**,
as in the [ThermoScan document](/ha-local-health/devices/irt6575/). Weights and heart rates
in the examples below are changed; the layout is the captured one.

## Advertisement

**Device.**

| Field | Value |
| --- | --- |
| Local name | `COLOR CONNECT` |
| Service UUIDs | `ffb0`, and `1530-1212-efde-1523-785feabcd123` (Nordic legacy firmware update) |
| Manufacturer data | Company id `0x2CAC`. Device type 2 (body fat scale), sub type 12, connectable; then the scale's address reversed and capability flags. No weight. |

**Device.** The advertisement is the same asleep, while weighing and with a weighing
waiting to be sent. Only its rate changes: about one advert a second asleep, many more
from the moment someone steps on until about a minute later. The scale keeps advertising
while asleep, and a connection turns its screen on.

## GATT layout

**Device.**

| Service | Characteristic | Properties | Content |
| --- | --- | --- | --- |
| `180a` Device Information | `2a24` to `2a29` | read | Identity above |
| `ffb0` | `ffb1` | write | Commands to the scale |
| | `ffb2` | notify | Live weight while weighing |
| | `ffb3` | indicate | Device info and weighings |
| | `ffb4` | write without response | File frames (pictures for the screen). Never used. |
| `1530-1212-efde-1523-785feabcd123` | `1531`, `1532`, `1534` | | Nordic legacy firmware update. **Never touched**, see the [scope policy](/ha-local-health/devices/scope-policy/). |

No pairing and no encryption.

## Framing

**Device**, both directions. A payload (command byte first) is cut into chunks of the
MTU minus 5 bytes. Each frame is
`[package u8][payload length u16][frame index u8][chunk][checksum u8]`, integers
big-endian; the length is the whole payload's. The checksum is `sum(chunk) & 0x1F`, with
the unit (0 = kg) in its top 3 bits. The scale uses the negotiated MTU: with a large one,
each payload arrives in one frame.

## Session

**Device.**

1. Subscribe to `ffb2` and `ffb3`.
2. The scale sends `AA`, its device info. Acknowledge it with `B0 | package | 00`.
3. Send `C0`, the current user, which also sets the scale's clock, then `C1`, the list
   of users. Both are acknowledged by the scale with `A0 | package | 00`.
4. Weighings kept while out of range arrive as `A5`, a new one as `A7`. Each is sent
   again until acknowledged with `B0`.

`BE` and `BF`, the variants of `C0` and `C1` without a name, are silently ignored by this
scale.

## Device info (`AA`)

**Device.** The first big-endian u32 holds the capabilities: heart rate, user info,
8 users, impedance in whole ohms. A later u32 announces support for names (shown on the
screen while the impedance is measured).

## Users (`C0`, `C1`)

**Device.** A user is 16 bytes:
`index u8 | height u8 (cm) | weight u16 | age u8 | start weight u16 | target weight u16 |
flags u8 | user id u32 | 2 bytes`. Weights are `kg × 100`; bit 7 of the age byte is set
for a man; flags `05` ask for impedance and heart rate. `C0` is
`C0 | time u32 | UTC offset s16 | user | name length u8 | name`, `C1` is
`C1 | n u8 | n × (user | name length u8 | name)`. Names are cut to 12 bytes of UTF-8.

**Unconfirmed**: how the scale picks a user among the list. The companion app suggests it
goes by the closest weight.

## Weighings (`A5`, `A7`)

**Device.** `time u32 | packed u32 | heart rate u8 | n u8 | n × impedance u16 | user id u32 |
flag u8 | 2 bytes`. `packed` bits 0-17 are grams. `time` is unix seconds once a `C0` set
the clock, seconds since power-up before that.

```text
a7 6b229b73 00011170 48 01 01f4 00000001 00 0000   70.00 kg, 72 bpm, 500 Ω, user 1
```

Live weight on `ffb2` is `A2 | state u8 | packed u32 | heart rate u8 | mode u8`; the
state goes 1 (weighing), 2 (impedance), 4 (heart rate).

**Device.** Weighed with nothing connected, five weighings came as `A5` at the next
connection, some without impedance or heart rate when stepped off early. A `B0` removes a
weighing from this queue only: the trend graphs on the scale's screen are kept apart and
survive it.

## Not yet known

- How many weighings the scale keeps while out of range.
- How the scale chooses among several users.
- Whether an ESPHome Bluetooth proxy passes on the faster advertising rate that marks a
  weighing.
- The body composition shown on the screen (fat, muscle) comes from a proprietary formula
  in the companion app; only the raw impedance is read.

## Implemented support

- Discovery on the name `COLOR CONNECT*`, setup without PIN or keys.
- One session when the advertising rate shows someone on the scale: acknowledge `AA`, send
  the clock and the users, acknowledge every weighing.
- The scale's users are the people linked to it, up to 8, with their height, birth date
  and sex from **Settings** > **People** and their last weight. A person without height,
  birth date or sex is not sent.
- Weight and heart rate on the device; weight, heart rate and BMI on each person, with
  statistics at the weighing time. Impedance as a device sensor, disabled by default.
- The screen is left as the scale draws it: the one setting tried (`B6`) is acknowledged
  and ignored.
