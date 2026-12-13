# Local Health: architecture note

Status: in beta (0.2.0b4), 2026-12-12. Written first as a proposal; each
section now says what is built and what is still planned. Every decision marked
**Open** must be settled with Cédric first.

## 1. Goal

One Home Assistant custom integration that keeps a person's health measurements
locally and permanently, shows them in a dedicated panel, and talks directly to
supported hardware over Bluetooth. A user installs one thing from HACS and gets
storage, history, export and the device drivers together.

The purpose is a precise and complete health history that lives outside the
proprietary platforms (Apple Health, Google Fitbit, Garmin, Withings) and never
loses a sample, unlike HA, which purges raw states as it goes. Three kinds of
sources feed it:

1. **First-party drivers** for devices it talks to directly (section 8).
2. **Official and third-party HA integrations** already installed (Google
   Health, Withings...): detected, proposed to the user, then collected
   automatically (section 7).
3. **Imports** of platform exports, for the history those integrations never
   expose (section 9).

It absorbs the standalone `ha-braun-ble` integration (`~/Development/ha-braun-ble`,
public as `cedhuf/ha-braun-ble`, v0.1.20): Braun becomes a built-in driver,
paired and configured from the panel, and the separate integration is retired
(section 11). It is also the home of the drivers for the open bracelet in design
(`~/Development/ESPBand`) and for later devices.

## 2. Why one integration and not several

- **Home Assistant does not keep raw data.** The recorder purges states after 10
  days by default. Only long-term statistics survive, as hourly mean, min and max.
  Two blood pressure readings taken ten minutes apart become one hourly row; the
  individual values are gone. For health data this is not acceptable.
- **A separate "storage" integration would not be installed.** HACS does not
  install dependencies of custom integrations. Users who install a device
  integration alone would get no storage at all. Bundling storage with the
  drivers guarantees every user has it.
- **An HA app (add-on) cannot own the Bluetooth link.** In typical setups, and in
  Cédric's, HA has no local adapter: every BLE device is reached through ESPHome
  Bluetooth proxies managed by HA's `bluetooth` integration. An app container would
  have to open its own connections to the proxies and compete with HA for their
  few connection slots. Device drivers must therefore run inside the integration.
- **Apps exist only on HA OS and Supervised installs.** Container and Core users
  cannot install one at all. An integration runs on every install type.

### Why SQLite and not InfluxDB

The storage need is: compact, lossless, readable by our panel, easy to export,
zero setup. InfluxDB brings nothing SQLite cannot do here, and costs setup:

- On Container and Core installs the user would have to deploy and configure
  InfluxDB alone. On HA OS an integration can install the community app through
  the Supervisor API (as Z-Wave JS and Matter do), but creating the database and
  its user still needs admin credentials inside InfluxDB. Fragile, and tied to an
  app we do not control.
- HA's own `influxdb` integration exports states stamped with HA's reception
  time, not the device's measurement time, so it cannot serve as the store.
- InfluxDB's real advantage is block compression of time series. Section 5 does
  the same inside SQLite, with comparable size (measured).
- A SQLite file under `/config` needs no setup, works on every install, is in
  every HA backup, and is itself an open export format.

## 3. Structure

```
custom_components/local_health/
  __init__.py, manifest.json, config_flow.py, const.py
  core/
    store.py         SQLite store: measurements table, changes log, migrations
    series.py        dense series: compressed hourly blocks and rollups (section 5)
    model.py         Measurement, Metric, Source dataclasses
    persons.py       mapping between sources and HA person entities
    statistics.py    HA long-term statistics derived from the store
    discovery.py     finds health entities of installed integrations (section 7)
    collector.py     listens to linked third-party entities (section 7)
    importers/       apple_health.py, google_takeout.py (section 9)
    export.py        CSV/JSON export per person
    panel.py         registers the sidebar panel and its websocket API
  devices/
    base.py          Driver interface
    braun/           ThermoScan 7 / 4, ExactFit (moved from ha-braun-ble)
    espband/         the open bracelet
    polar/           Open: see section 8
    terraillon/      Open: only if Cédric buys a device
  frontend/          panel bundle (built JS, shipped in the repo)
```

The current Braun code already follows this split in spirit: `protocols/` holds
the per-model decoding, `kinds.py` the measurement kinds, `coordinator.py` the
link and attribution. The move is mostly relocation, plus replacing its
statistics writer (section 6).

## 4. Measurement model

Two shapes, because the volumes differ by four orders of magnitude:

- **Discrete measurements** (a temperature, a blood pressure reading, a weight, a
  sleep session): few per day, rich metadata. One row each, schema below.
- **Dense series** (heart rate at 1 Hz, beat-to-beat intervals, SpO2 per minute
  from a wearable): tens of thousands of samples per person per day, no
  per-sample metadata. Stored as compressed blocks (section 5).

Both share the metric names, units, person attribution and `source` below; the
export and the panel present them as one history.

Every discrete value, whatever its source, becomes one row:

| Field | Type | Notes |
|---|---|---|
| `id` | text | stable, unique: source id + device record id, or a hash. Deduplication key |
| `person_id` | text or null | internal person id from the `persons` table (section 16); null while unattributed |
| `metric` | text | canonical name, see below |
| `value` | real | in the canonical unit of the metric |
| `unit` | text | canonical unit, stored explicitly |
| `measured_at` | timestamp (UTC) | **the device's measurement time**, never the HA reception time when the device gives one |
| `received_at` | timestamp (UTC) | when HA got it |
| `source` | text | `braun`, `espband`, `google_health`, `apple_health_import`... |
| `device_id` | text or null | HA device registry id |
| `session_id` | text or null | groups readings taken together (a blood pressure series, a sleep session) |
| `extra` | JSON | fields specific to a source: cuff position, arrhythmia flag, sleep stage... |

Canonical metrics (first set): `body_temperature`, `blood_pressure_systolic`,
`blood_pressure_diastolic`, `pulse`, `heart_rate`, `resting_heart_rate`, `hrv_rmssd`,
`hrv_sdnn`, `spo2`, `respiratory_rate`, `weight`, `body_fat`, `steps`,
`sleep_session` (value = minutes asleep, stages in `extra`). Units follow HA
conventions (°C, mmHg, bpm, ms, %, kg). Conversion happens once, at ingestion.

Blood pressure is three rows sharing a `session_id`, so the panel can apply the
home measurement protocol (French "règle des 3": three readings morning and
evening, 1 to 2 minutes apart, three days in a row) and show protocol averages.

## 5. Storage

One SQLite file at `/config/local_health/health.db`. It lives under `/config`, so
HA backups include it with no setup. `.storage` JSON is not used for
measurements: an Apple Health import alone is millions of rows.

### Tables

- `measurements`: discrete measurements, schema of section 4.
- `series`: one row per (person, metric, source) dense series, with its unit and
  its storage scale (below).
- `blocks`: `(series_id, hour, data)`, primary key `(series_id, hour)`,
  `WITHOUT ROWID`. `data` holds every sample of that hour, as timestamps and
  values delta-encoded then zlib-compressed. Samples at irregular times
  (beat-to-beat intervals) keep their own timestamps; regular ones may store a
  start time and a period.
- `rollups_minute`, `rollups_hour`: `(series_id, bucket, count, mean, min, max)`,
  written with each block. The panel reads these; it decompresses a block only
  when the user zooms into raw samples.
- `changes`: log of explicit corrections (section "No data loss").
- `schema_version`, with migrations from day one.

### Measured sizes

Benchmark on 2026-12-12: one week of 1 Hz heart rate for one person.

| Layout | Per person per day | Family of 4, two 1 Hz series each, per year |
|---|---|---|
| One row per sample, section 4 schema (text ids, ISO dates) | 22.9 MB | ~67 GB |
| Narrow table `(series_id, ts, value)` `WITHOUT ROWID` | 1.6 MB | ~4.7 GB |
| Hourly compressed blocks | 0.11 MB | ~0.3 GB |

The test used random values; real heart rate changes little from one second to
the next and should compress better.

Real data, 2026-12-12: a nine-year Apple Health export (874,000 heart rate
samples, 21,000 discrete measurements, 4,500 daily steps and sleep rows) imports
in 17 s on a laptop into a 28 MB database; importing it again adds nothing. Inserts reached 2 M rows/s and a one-day
range query took 2 ms on the narrow table: speed is not the constraint, size is.
Still to measure: compression on real data, and block decompression cost on a
Raspberry Pi.

### No data loss

- **Every raw sample is kept** with its exact timestamp. Compression is lossless.
  Rollups are added next to the raw data, never in its place.
- **Each metric keeps its real precision.** Values are stored as integers in the
  metric's resolution, declared per series (bpm, %, ms as is; temperature in
  hundredths of a degree). Nothing is rounded silently to fit a narrower type.
- **No automatic purge.** Deletion exists only as an explicit action (a wrong
  reading, or "forget this person"), recorded in `changes`. Reattribution to
  another person is recorded the same way.
- **Durability**: WAL mode, each block and each batch of measurements written in
  one transaction. The integration implements HA's backup hooks
  (`async_pre_backup` / `async_post_backup`) to checkpoint and pause writes, so a
  backup never captures a half-written file. Samples arriving during the pause
  are buffered in memory and written after.
- A block of the current hour is rewritten as samples arrive; samples are also
  buffered so an HA restart loses at most the unflushed seconds (flush interval
  to settle during phase 1).
- All database work runs in the executor, never in the event loop.

### Duplicates across sources

Apps forward readings to each other (Withings and Google Health to Apple
Health), so one reading can arrive through two paths. Built in 0.2.0b4
(`core/duplicates.py`):

- An **origin** is a source plus, for an import, the app behind it
  (`apple_health/Withings`).
- Two readings are the same when they share person and metric, come from two
  origins, are at most 5 minutes apart, and differ by at most 1% plus the
  metric's resolution. Steps and sleep (one value per day) match on the local
  day alone.
- Settling a pair (person, metric, two origins) either keeps both, or keeps
  one: the other side's copies are deleted, each logged in `changes`, and a row
  in `rules` makes every later insert (import or collector) skip a copy of the
  preferred origin, or replace a copy of the other one. Readings found under
  one origin only are never touched, so years of Apple-only history stay.
- Nothing is merged silently: the panel lists the pairs and the user decides.

Minute means (`rollups_minute`) are written only for hours with more than 120
samples. An Apple Watch measures every few minutes, so for it they copied each
sample; dropping them halved the real database (28 to 13 MB).

## 6. Long-term statistics

The store is the source of truth. HA statistics are a derived view, so the
native history graphs, energy-style cards and other integrations keep working.

- Per person and metric, an external statistic `local_health:<person>_<metric>`.
- Each hourly row is **recomputed from the store** (count, mean, min, max) every
  time a measurement in that hour is added or changed. For dense series it is
  copied from `rollups_hour`.

This fixes a bug in `ha-braun-ble` 0.1.20 (`coordinator.py`,
`_async_add_statistic`): the hourly mean is updated as `(stored_mean + new) / 2`,
correct for two readings, wrong from the third (120, 130, 140 gives 132.5 instead
of 130). The fix should also ship as a 0.1.x patch of `ha-braun-ble` for users who
have not migrated.

## 7. Linking integrations already installed

The integration finds health data that other HA integrations already expose,
proposes it, and once the user accepts, collects it automatically with no further
action.

1. **Detect**, at setup and whenever HA adds an entity or a config entry
   (entity registry and config entry events), so an integration installed later
   is found the moment it appears. Entities are grouped by integration
   (`platform`): `withings`, `google_health`, `garmin_connect`, `fitbit`...
2. **Recognise** health entities:
   - a built-in table for known integrations, keyed on the entity's `unique_id`
     suffix or translation key (exact and stable);
   - otherwise device class and unit (weight in kg, temperature on a person-worn
     device, bpm, mmHg, %).
   Entities that match neither are listed as "unrecognised", selectable with a
   manual metric choice.
3. **Propose**: a persistent notification ("Withings found: 6 health
   measurements") and a badge on the panel's Sources page. The proposal card shows
   which metric each entity maps to, a person selector (default: the HA person
   whose user created that config entry, else ask), and recognised entities
   pre-ticked. One click links them. Nothing is collected before that click:
   health data from another account may belong to someone else.
4. **Backfill** at link time, from what HA still holds:
   - raw states from the recorder (the last `purge_keep_days`, 10 by default),
     stored as measurements;
   - older long-term statistics, optionally, stored as hourly aggregates flagged
     as such (`extra.resolution = "hour"`, source `ha_statistics`), never
     presented as raw readings.
5. **Collect**: the collector subscribes to state changes of linked entities
   and writes each new valid value with `source` = that integration. From then on
   it runs without user action, across restarts.
6. **Follow changes**: a recognised entity that later appears on an already
   linked config entry (a new metric after an integration update) is linked
   automatically and announced; a per-source setting turns this off. An entity
   that disappears is reported on the Sources page; its stored data stays.

The same metric may arrive from several sources (a Withings scale through the
integration and through an import). All rows are kept, each with its `source`;
the panel shows one preferred source per person and metric, chosen by the user,
with the others one click away.

Limits to state in the panel, not hide:

- A polled integration only exposes what HA sees. Google Health is polled every 15
  minutes and gives daily totals and daily resting heart rate, not minute data.
  Fine-grained history comes from the importers (section 9).
- For third-party entities, `measured_at` is the HA state change time unless the
  entity carries a timestamp attribute that the mapping table knows. A value
  recognised as daily (a day's total, a night's sleep, a daily resting heart
  rate) is one row per day, dated at local midnight like Apple Health's daily
  summaries, so duplicate detection pairs the two. Day counters (steps, active
  energy, distance, floors) also keep every state as a sample of a dense series
  (person, metric, platform): the running total as the sensor showed it, so the
  day can be read hour by hour (`Store.counted_hours`, by differences). These
  counter series are detail only: the latest reading and the trend charts
  (`Store.latest`, `Store.dense_means`) leave them out and read the daily rows.
- Identical consecutive values do not produce a state change in HA, so they are
  not seen. Acceptable for daily totals; this is why first-party drivers emit
  events instead (section 8).

## 8. First-party drivers

Built-in drivers replace standalone device integrations: Braun first, then
ESPBand and later devices. Everything about a device (discovery, pairing, person
mapping, removal) happens in the panel's Devices page; there is no separate
integration to install and no HA config flow to go through per device.

Layout (see CONTRIBUTING.md): `devices/<manufacturer>/` holds the model
profiles (`PROFILES`) and protocols; `devices/kinds.py` the measurement kinds;
`devices/device.py` the generic runtime; `devices/flow.py` the pairing flow.

- **Bluetooth matchers** (local name, service UUID) are declared in
  `manifest.json`, so HA proposes Local Health itself when a supported device
  shows up and the integration is not configured yet. Once it is, the panel's
  devices list shows supported devices in range, from HA's Bluetooth cache.
- **Pairing** is a Home Assistant subentry flow (`device` subentries of the
  single entry). The panel drives it through HA's own flow API and renders its
  steps from the data schema, so the same flow also works from HA's integration
  page. Reconfiguring a subentry edits its people and notified phones.
- **People**: a device lists store persons, each optionally tied to a device
  user button. New names typed in the flow become store persons.
- **Unattributed measurements** are stored right away with no person, queued,
  and attributed later from a phone notification, the panel or the device's
  buttons. Ignoring one deletes it through the logged `delete_measurement`.
- **Statistics** are recomputed per hour from the store
  (`local_health:<person id>_<metric>`), so several devices measuring the same
  person feed one statistic.

Drivers never write to the store directly: they hand measurements to the core,
which deduplicates, stores, attributes, updates statistics and fires
`local_health_measurement` (person, metric, value, measured_at, source) for
automations and the logbook.

Adding new compatible hardware: the user brings the device in range, the
Devices page shows it, the pairing wizard pairs it, and the person mapping step
(device user slot to HA person) attaches it to a person. No YAML, no restart, no
other integration.

### Device notes

- **Braun**: ThermoScan 7 (IRT6520), ThermoScan 4 / IRT6575, ExactFit 5 Connect
  (BUA6350). Existing protocols, captures and `docs/scope-policy.md` move as they
  are. The scope policy (no firmware writes, no cloud, no unverified claims)
  becomes the policy of the whole project.
- **ESPBand**: its specification already asks for an HA integration with its own
  database and open export (`specification.md`, R-DAT-4, R-DAT-5, R-DAT-10). This
  project is that integration. Define the band's sync format together with
  section 4, so per-minute aggregates and beat-to-beat intervals map to metrics
  without a translation layer.
- **Polar**: Open. Polar's official SDK targets mobile apps. Before promising
  support, check whether the devices of interest expose their data over plain BLE
  (standard Heart Rate Service, or a documented protocol) reachable from Python
  through the proxies.
- **Terraillon**: Open. Only if a device is bought; check whether the scale uses
  the standard Weight Scale or Body Composition GATT services.

## 9. Imports and export

- **Apple Health** (built, 0.2.0b3, `importers/apple_health.py`): the zip from
  the Health app, read without unzipping, `export.xml` stream-parsed (1.8 GB
  uncompressed on a real export). Mapping:
  - heart rate, steps, active energy, distance and floors go to dense series,
    one per app (`apple_health/<sourceName>`), rounded to the series resolution
    (`sample_scale`: finer than the daily value for the counters); imports
    before 0.2.0b8 kept heart rate without the app, and the next import drops
    that series;
  - resting and walking heart rate, HRV (SDNN), SpO₂, respiratory rate,
    weight, body fat, lean body mass, BMI, height, VO₂ max, blood pressure, body
    temperature, sleeping wrist temperature and breathing disturbances become
    measurements, with `sourceName` in `extra`;
  - steps, active energy, walking and running distance, floors and sleep are
    also summed per day and per app, and the daily row keeps the largest total
    (iPhone and Watch count the same steps); the other apps stay in their
    series; a night belongs to the day one wakes up;
  - records repeated inside a correlation or a workout are skipped;
  - every other record type, workouts and activity summaries are counted, not
    stored: the counts go with the import result (`skipped`) and the panel
    lists them. Measured on a real export: 3.2 M records left out, mostly
    basal energy, walking metrics and sound exposure; the store is 20 MB after
    a full import, in 23 s.
  Sleep stages (core, deep, REM, awake, and in-bed time as `inbed`) of every
  app go to `sleep_stages` (person, night, origin, start, end, stage), replaced
  per night and app on each import. Reading picks, per night, the app with
  stages that slept longest; in-bed time is stored, not shown. Record
  metadata (device, motion context and the like) is not kept yet.
- **Upload**: the panel posts the raw zip to `/api/local_health/import` (admin
  only), streamed to a temporary file. HA's `file_upload` is not used: it caps
  files at 100 MB and a Takeout export is several hundred.
- **Google Health / Fitbit Takeout**: per-type CSV folders. Known traps found on a
  real export: sleep sessions appear twice (`sleep_session_v1` and `v2`
  algorithms, keep one); minute calories before the user owned a device are
  basal-rate filler (about 1.05 kcal/min), not measurements.
- Imports run as a background job with progress in the panel
  (`local_health/import/subscribe`) and are idempotent (deduplication by `id`).
  The last one is recorded in `settings` (`import_apple_health`: date, person,
  counts) and shown in the settings list. Readings that also come from an
  integration are handled by the duplicate rules (section 5).
  **Not built yet**: backfilling HA long-term statistics from imported data, and
  the Google Takeout importer.
- **Export** (built, `transfer.py`, `GET /api/local_health/export`, admin only):
  - `format=csv`: a zip of `persons.csv`, `measurements.csv` and `samples.csv`,
    for everyone or one person, canonical units, times in ISO 8601 UTC. CSV
    rather than JSON: it opens in any spreadsheet, and a 1 Hz series stays a
    flat table. Measured on the real Apple import: 1.7 s, 4.8 MB zipped (79 MB
    of CSV).
  - `format=sqlite`: a consistent copy through SQLite's backup API, taken while
    the store keeps running.
  Not built: a `local_health.export` action, and a period filter.

## 10. Panel

Built in 0.2.0b4:

- **Tiles**: one component (`Tile.svelte`) for a metric of a person, used on
  both pages: icon and colour of the metric, latest value and age, a small SVG
  chart of the period (`Spark.svelte`: line, daily bars, blood pressure sticks),
  and one line under it (average, change for body composition, a fever or
  blood pressure badge). Colours belong to metrics, not to people.
- **Home**: a strip of things to look at (a fever under 24 hours old, readings
  waiting for a person), a strip of the household's latest readings
  (`local_health/recent`), then each person's first four tiles over 30 days.
  People without readings share one line. Integrations with unlinked
  entities are offered once each; *No thanks* stores the entities in the
  `dismissed_entities` setting (`local_health/offers/dismiss`).
- **Person page**: a personal band, then *The day* and *Trends*.
  `local_health/day` returns one local date of a person: its readings, the
  night that ended that morning, heart rate by hour, and the mean of the
  daily metrics over the seven days before. The band reads today from it: a
  sentence built from fixed rules (night length, steps against that mean,
  the latest blood pressure category, a fever), the sleep score or else the
  night's length inside its ring, up to four key readings (blood pressure,
  weight, temperature, SpO₂, HRV) laid out one row, two by two or one per line
  so none is left alone, and three metrics against the week. *The day* reads the
  selected date the same way, so a day's total is only ever shown as that
  day's. Its night and activity cards keep the same zones whatever the day
  holds (a "–" or an empty chart where a value is missing), so they keep one
  size from day to day. *Trends* groups the tiles by theme (`GROUPS` in `readings.js`) over
  the chosen period; daily metrics show there as one bar a day, a week past
  nine weeks. A theme's first tile is drawn larger. *Edit* reorders
  and hides tiles; the layout is saved in HA user data
  (`frontend/set_user_data`, key `local_health`) and also orders the home page.
- **Metric page** (`/person/<id>/<row>`, from a chart): larger chart with the
  period's lowest, average and highest value; origins with count and span
  (`local_health/metric`); readings newest first by day, 100 at a time
  (`local_health/readings`), blood pressure halves joined by time and origin;
  dense series hour by hour (`local_health/hours`). Admins delete a reading
  (`local_health/readings/delete`) or an hour (`local_health/hours/delete`),
  each logged in `changes` with what it removed; the panel waits five seconds
  before sending, which is the undo.
- **Settings** (admins), short lists that each open their own page:
  - *Integrations*: the sensors to link, per integration.
  - *Devices*: details, people and phones, pairing a new one.
  - *Imported files*: Apple Health, with the date of the last import.
  - *Your data*: clean up duplicates (pairs of sources, per metric or all at
    once, and the rules in place), export (CSV or SQLite).

The original plan follows.

- Registered by the integration as a sidebar panel ("Santé" / "Health"),
  admin-configurable visibility per HA user.
- Pages: Overview per person; Metric detail (raw points, not hourly means);
  Blood pressure protocol view; Sources (section 7: proposals, linked
  integrations, preferred source per metric); Devices (section 8: devices found
  in range, pairing wizard, person mapping, removal, pending records to
  attribute, which the Braun integration handles today with persistent
  notifications); Import and export.
- The panel is the integration's only configuration surface. HA's own
  integration page keeps the single config entry and its device subentries, and
  its options link to the panel.
- Talks to the backend through a websocket API owned by the integration. No
  direct database access from the frontend.
- Built with HA's frontend conventions so it follows the user's theme.

### Standalone app (PWA)

The panel has a direct URL (`https://<ha>/local-health`), and the companion app
can open it by deep link. But "Add to home screen" on that page installs HA's own
PWA, whose manifest starts on the default dashboard with the full sidebar. For an
app that shows only Local Health, the integration serves a second entry point:

- A page at its own path (for example `/local_health_app/`), registered with
  `hass.http.async_register_static_paths`, with **its own web manifest** (name
  "Local Health", our icon, `start_url` and `scope` on that path).
- Login through HA's standard OAuth flow, as HA's own frontend does
  (`home-assistant-js-websocket` `getAuth`, `client_id` = the app's URL, same
  origin). No extra credentials; works locally and through Nabu Casa or any
  reverse proxy that serves HA.
- **The same frontend bundle** as the panel. In the sidebar it receives `hass`
  from HA; standalone it opens its own websocket connection with the same
  commands.
- **Its own service worker, scoped to that path.** HA's service worker has scope
  `/` and would otherwise control the page; the most specific scope wins. Its
  rules are in flux (frontend PR #54790 reworks navigation handling, issue #53963
  shows any URL containing `/static/` is cached forever), so no path of ours may
  contain `/static/`.

To verify in phase 2, on real devices: install from Safari on iOS and Chrome on
Android, login, token refresh after a week, and behaviour across an HA frontend
upgrade.

### What HA allows for a custom panel

The panel can be a full application; HACS and Alarmo are integrations that ship
their own panel the same way.

- **Registration**: the integration serves its bundle as static files and
  registers a sidebar panel (title, icon, `require_admin`). The panel shows in the
  mobile companion app too.
- **Free content**: the panel is a web component loaded from that bundle. Any
  framework compiled to it works (Lit, Svelte, React), with internal routing,
  animations and charts. Option `embed_iframe` isolates its CSS completely.
- **What HA passes in**: a live `hass` object (states, theme, language, user,
  service calls, websocket connection), plus `narrow` and `route`. The
  integration's own websocket commands go through the same connection.
- **Theming**: follow the user's theme and dark mode through HA's CSS variables
  (`--primary-color`, `--card-background-color`, `--primary-text-color`...).

Constraints the build must respect:

- **HA's internal components are not a public API.** `ha-card`, `ha-button` and
  HA's ECharts wrapper change between releases without notice. Use our own
  components and our own ECharts build; take only the CSS variables from HA.
- **Mobile first**: handle `narrow` (small screens and the companion app web
  view) from the start.
- **No server-side rendering**: aggregate on the Python side (per day, per hour,
  downsampled series) before sending; never ship years of raw heart rate to the
  browser.
- **Bundle size**: loaded when the panel opens; split by page and tree-shake
  ECharts.

## 11. Migration from ha-braun-ble

Decided 2026-12-12: the project is named **Local Health**, and it is built in
the existing repository, renamed from `cedhuf/ha-braun-ble` to
`cedhuf/ha-local-health`. The repository is already in the HACS default list;
HACS updates its records for renamed repositories by itself, so the default
inclusion is kept without a new review. GitHub redirects the old URLs. Update by
hand: the manifest's `documentation` and `issue_tracker`, README links, and any
GitHub Pages URL (Pages does not redirect).

`migrate.py` runs at every setup and takes over each `ha_braun_ble` entry:

- person subentries become store persons (tied to their HA person when they
  had one); the device becomes a `device` subentry with its keys, people,
  phones and options; a disabled entry gives a turned off device;
- pending measurements and the last record move over, into the store too;
- entity ids are kept: the old entry is removed first, then each entity is
  pre-registered under its new unique id with the old object id;
- long-term statistics are copied to the new statistic ids, then the old ones
  are cleared (the recorder cannot rename external statistics);
- the old entry is deleted, and a repair asks to remove the leftover
  `custom_components/ha_braun_ble` folder while it exists.

Event names change from `ha_braun_ble_*` to `local_health_*`; automations on
the old events need updating. Still to verify with a pre-release: what HACS does
with the old folder when the manifest domain changes.

## 12. Visibility in HACS

HACS search matches name, description and repository name. Users looking for
"Braun" must still find it:

- Display name and description lead with the brands: "Local Health: Braun
  ThermoScan and ExactFit, open bracelet, local Bluetooth health devices".
- Icon: `assets/icon.svg` (house, heart, ECG trace), exported at 512 px as
  `assets/icon@2x.png`.
- GitHub topics: `braun`, `thermoscan`, `blood-pressure`, `bluetooth`, `health`,
  `home-assistant`, plus each brand added later.
- README: one section per brand with the exact supported models.

## 13. Prior art (checked 2026-12-12)

Nothing found that combines permanent raw storage, direct device drivers and
automatic collection from other integrations. Closest projects:

- **HA Health-O-Mat** (`Popoboxxo/ha-health-o-mat`): manual health diary (drinks,
  blood pressure, lab values), own store file, optional sidebar panel, CSV
  export. No devices, no imports; retention archives old entries.
- **HA.Health.Addon** (`GrzegorzRussek/HA.Health.Addon`): manual entry of blood
  pressure, weight, SpO2... through services. Storage not documented, no panel.
- **Custom Records** (`maxwroc/custom_records`, formerly `custom_metrics`):
  generic user-defined records in its own SQLite, CSV import/export, a card. No
  devices, no imports.
- **Life Dashboard** (`owen282000/life-dashboard-ha`): pushes Health Connect /
  Apple Health data from paid phone apps into HA; keeps latest values and
  hourly statistics, not every reading.
- **Medisana BLE** (HA community): local BLE driver for blood pressure and
  temperature devices, the same shape as `ha-braun-ble`. A candidate driver to
  absorb or interoperate with.
- **Open Health Sync** (several GitHub forks): self-hosted aggregator outside HA
  (Go + Postgres) for Apple Health, Withings and others. No HA, no BLE.

The manual-entry projects show demand for a panel and per-person history; none
of them is a data source we would link to, but their manual entry use case is
worth covering later.

## 14. Non-goals

- No cloud, no vendor account, no telemetry.
- Not a medical device, no diagnosis. The blood pressure view shows protocol
  averages, never an interpretation.
- No reimplementation of third-party integrations (Google Health, Garmin): they
  are linked, not replaced.
- No writing to device firmware (scope policy).

## 15. Phases

1. Core: model, SQLite store (measurements, blocks, rollups, backup hooks),
   statistics recompute, export. Braun moved in as the first driver; tests ported
   from `ha-braun-ble/tests`. **Done.**
2. Panel: overview, metric detail, blood pressure view, devices page with the
   pairing wizard (Braun configurable from the panel only). **Done: overview,
   person charts, metric pages, devices and pairing. Not built: blood pressure
   view.**
3. Sources page and collector for installed integrations (section 7). **Done**;
   each source's kept and not-yet-kept data is listed in `docs/sources/`.
4. Importers (Apple Health, Google Takeout). **Apple Health done; Google Takeout
   not started.**
5. Repository rename and migration of `ha_braun_ble` entries (section 11).
   **Migration done; rename not yet.**
6. ESPBand driver, in step with the band's firmware.

## 16. Decisions

- 2026-12-12: name **Local Health**, domain `local_health`, repository
  `cedhuf/ha-braun-ble` renamed to `cedhuf/ha-local-health` (section 11).
- 2026-12-12: phase 1 is developed on a `local-health` branch of the existing
  repository, in its own worktree; `main` stays releasable for 0.1.x fixes until
  the rename. The hourly mean fix (section 6) ships first as 0.1.21.
- 2026-12-12: a person is either an HA `person` entity or a person without an HA
  account (children, guests), as Braun person subentries allow today. A
  `persons` table gives each one a stable internal id, a display name and an
  optional HA `person` entity id. Measurements reference the internal id, so a
  person can later be linked to an HA person without rewriting measurements.

## 17. Open questions

1. Decided 2026-12-12: the panel is Svelte 5 compiled to a web component, with
   ECharts for charts (section 10).
2. Retention controls: keep everything by default; offer deletion per person for
   privacy (GDPR-style "forget this person").
3. Polar and Terraillon feasibility (section 8).
4. Flush interval for dense samples, which bounds what an HA restart can lose
   (section 5).
5. Whether backfilling older HA long-term statistics at link time is on or off
   by default (section 7).
6. Sleep stages from integrations: HA integrations expose only nightly totals
   per stage, not a timeline. Whether to store those totals is not decided.
