# Contributing to Local Health

Support for more health devices is welcome. A new model should not need changes to the core.

---

## Device architecture

Every exact model has a profile that declares what it is, and the core never names a model. Devices live in `custom_components/local_health/devices/`, one package per manufacturer.

| Part | File | Role |
|---|---|---|
| Model profile | `devices/<manufacturer>/__init__.py` | `PROFILES`: exact model id, manufacturer, display name, BLE name prefixes, advertised service UUID, the protocol's session runner, the measurement kind, an optional `PinPairing`, device users and whether a battery is reported |
| Protocol | `devices/<manufacturer>/protocols/<family>.py` | Pairing when needed, the Bluetooth session, reading and acknowledging records, decoding them into a record dict. Braun: `thermoscan.py` (encrypted, PIN) and `exactfit.py` (plain, standard blood pressure layout) |
| Measurement kind | `devices/kinds.py` | Record fields and the store metric of each, device and per-person sensors, long-term statistics, the short text used in notifications and the activity log |
| Registry | `devices/__init__.py` | Gathers every manufacturer's `PROFILES` and recognises a model from an advertisement |
| Core | `devices/device.py`, `devices/flow.py`, `sensor.py`, `button.py` | Sessions, pairing, people, the attribution queue, notifications, statistics, events. Measurements go to the Local Health store |

A protocol session receives the `Device`, a connected `BleakClient` and an `asyncio.Event` set on disconnection. It awaits `device.async_add_record(record)` for each measurement and `device.async_synced()` after each batch, may call `device.async_failed_reading(record)`, reads its keys from `device.config`, and may fill `device.data` with `battery`, `model_number` and `firmware` (`devices/gatt.py` reads the standard ones). A record carries at least `timestamp` (ISO 8601, UTC), the kind's value fields and `raw_hex`, plus `user` when the device has its own users.

---

## Adding a model

1. **Capture the advertisement** (local name, service UUIDs, manufacturer data) and the GATT layout. Document them in `docs/src/content/docs/devices/<model>.md` (the site's device pages), following [the ThermoScan one](https://cedhuf.github.io/ha-local-health/devices/irt6575/) and the [scope policy](https://cedhuf.github.io/ha-local-health/devices/scope-policy/), with sample payloads and serial numbers masked.
2. **Reuse or write a protocol.** A model that speaks an existing protocol only needs a profile. Otherwise add `devices/<manufacturer>/protocols/<family>.py` with `async_run_session` and a record parser, plus a test decoding captured payloads in `tests/`.
3. **Reuse or add a measurement kind** in `devices/kinds.py`, mapping each value field to a metric of `core/model.py`, with its translations in `translations/*.json`.
4. **Register the profile** in the manufacturer's `PROFILES` (a new manufacturer package is added to `devices/__init__.py`), and add a Bluetooth matcher to `manifest.json`.

Only claim support for a model after testing it on the real device.

---

## Pull requests

1. Fork the repository and create a branch per model, for example `feat/support-bua6350`.
2. Run `uv run --group dev ruff check .` and `uv run --group dev pytest`.
3. Include captures or sample payloads, with serial numbers and addresses masked.
4. Open the pull request against `main`.
