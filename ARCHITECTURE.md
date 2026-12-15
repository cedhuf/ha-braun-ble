# Local Health: architecture

How Local Health is built, and why. What it does for users is in the README;
adding a device is in CONTRIBUTING.md.

## 1. Goal

One Home Assistant custom integration that keeps a household's health
measurements locally and permanently, shows them in its own panel, and talks
directly to supported hardware over Bluetooth. One install from HACS gives
storage, history, export and the device drivers together.

Three kinds of sources feed it:

1. **First-party drivers** for devices it talks to directly (section 7).
2. **HA integrations** already installed (Withings, Google Health...): detected,
   proposed, then collected automatically (section 6).
3. **Imports** of platform exports, for the history those integrations never
   expose (section 8).

## 2. Structure

```
custom_components/local_health/
  __init__.py      setup, the store per entry, backup hooks (backup.py)
  core/            no Home Assistant import, unit tested on its own
    store.py       SQLite store: persons, measurements, dense series, change log
    ranking.py     the store's sources and their order, day totals (mixed into Store)
    admin.py       size, compression, deletion, restore, CSV export (mixed into Store)
    migrations.py  the schema, one script per version
    priority.py    which source counts, as pure functions
    series.py      dense series: compressed hourly blocks and rollups
    model.py       metrics: unit, storage scale, daily or day counter
    discovery.py   recognises health entities of other integrations
    sources.py     what measured a reading: family and kind of each origin
    duplicates.py  what makes two readings the same
  collector.py     links and collects entities of other integrations
  importers/       apple_health.py, google_takeout.py
  transfer.py      imports run in the background, export (CSV, SQLite)
  panel.py         serves the panel and its websocket API
  devices/         first-party drivers (section 7)
  migrate.py       takes over ha_braun_ble entries (section 10)
  sensor.py, button.py, logbook.py
frontend/          Svelte 5 panel, built into custom_components/local_health/frontend
  src/i18n/        one file per language; App.svelte holds the theme variables
                   and the shared controls (lh-card, lh-button, lh-select)
```

## 3. Why one integration and not several

- **Home Assistant does not keep raw data.** The recorder purges states after 10
  days by default. Only long-term statistics survive, as hourly mean, min and max.
  Two blood pressure readings taken ten minutes apart become one hourly row; the
  individual values are gone. For health data this is not acceptable.
- **A separate "storage" integration would not be installed.** HACS does not
  install dependencies of custom integrations. Users who install a device
  integration alone would get no storage at all. Bundling storage with the
  drivers guarantees every user has it.
- **An HA app (add-on) cannot own the Bluetooth link.** In typical setups, HA has no local adapter: every BLE device is reached through ESPHome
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
| `person_id` | text or null | internal person id from the `persons` table; null while unattributed |
| `metric` | text | canonical name, see below |
| `value` | real | in the canonical unit of the metric |
| `unit` | text | canonical unit, stored explicitly |
| `measured_at` | timestamp (UTC) | **the device's measurement time**, never the HA reception time when the device gives one |
| `received_at` | timestamp (UTC) | when HA got it |
| `source` | text | `braun`, `withings`, `google_health`, `apple_health`... |
| `device_id` | text or null | HA device registry id |
| `session_id` | text or null | groups readings taken together (a blood pressure series, a sleep session) |
| `extra` | JSON | fields specific to a source: cuff position, arrhythmia flag, sleep stage... |

Metrics, their canonical units and storage scales are declared in `core/model.py`.
Units follow HA conventions (°C, mmHg, bpm, ms, %, kg). Conversion happens once,
at ingestion.

Blood pressure is three rows (systolic, diastolic, pulse) sharing a
`session_id`.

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
  values delta-encoded then zlib-compressed. Every sample keeps its own timestamp;
  a sample counted over an interval (Apple's steps, energy, distance, floors)
  also keeps its duration, so two devices counting the same minutes can be told
  apart. Blocks of instants (heart rate) carry no durations. Measured on a
  ten-year export: durations add 20 % to the blocks (16.4 to 19.8 MB).
- `rollups_minute`, `rollups_hour`: `(series_id, bucket, count, mean, min, max)`,
  written with each block. The panel reads these; it decompresses a block only
  when the user zooms into raw samples.
- `sleep_stages`: `(person, night, origin, start, end, stage)`, the timeline of
  each night per app.
- `sources`: family and kind of each origin (below).
- `persons`, `links` (linked entities), `settings`.
- `changes`: log of explicit corrections (section "No data loss").
- Migrations are numbered and tracked with `PRAGMA user_version`.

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

### Sources

An origin names the path a reading came by, the writer behind it, and that
writer's device model when the path tells it: `withings`,
`apple_health/Withings`, `apple_health/Withings/Withings Scale`. The `sources`
table gives each origin a **family** (one kind of device across renames and
models: "Apple Watch", "Withings Scale") and a **kind**: `device`, `phone`, or
`app` (computed from other data, entered by hand, or relayed).

Each importer gives the kind, since only its format says it: Apple's `device`
description gives manufacturer and model (Apple names every iPhone `iPhone`, so
that model is a phone; a device named "X via Y" is a relay, so an app; a short
list of apps that never name their device covers the rest). `core/sources.py`
holds no device names: it names families from manufacturer and model, lends a
writer's single family to its records without a model, and defaults an HA
integration to a device, `mobile_app` to a phone, any other writer to an app.
A choice the user
makes (`Store.set_source`) is kept by later imports.

The same app can be several sources. Measured on a ten-year export: "Withings"
in Apple Health wrote for a scale, a bed sensor, and active energy its app
computed from the iPhone ("Withings Tracker", named "Apple Watch via Apple
Health").

### Priority

When several sources measured the same thing, all are kept and the reading
decides which counts (`core/priority.py`), so changing the order later corrects
the whole history.

- **Order**: per person, a list of families for all metrics and per metric
  (setting `order:<person>`); then by kind, a device before a phone before an
  app.
- **Day counters** (steps, energy, distance, floors): a source that counted
  anything in an hour takes the whole hour; worse sources count only outside
  it, and an interval with nothing counted takes nothing. Checked against the
  Apple Health app on five days: the same totals, to 0.4 %, where a plain sum
  of watch and phone was up to 74 % too high. Totals per local day are kept in
  `day_totals`, rebuilt for the days an import or a collected state touches and
  for all days when the order changes; a day with no samples keeps its daily
  row.
- **Other daily values** (a night's sleep, sleep stages, energy totals): the
  best-ranked origin of each day.
- **Dense series** (heart rate): the best-ranked source of each hour.
- **Sleep stages**: of the sources that know stages, the best-ranked for the
  night's sleep, then the one that slept longest.
- **Spot readings** are not ranked: two weighings are two events.

The export and a metric's page of readings keep every source. Settings, Order
of sources, lists the metrics several families measured, folded, with the first
one (`Store.ranked_sources`, which counts nothing); opening one counts the hours,
days or nights its families measured alone and together (`Store.conflicts` for
that metric). A new order recounts only the day counters whose order changed. A
bin deletes what one family recorded of one metric, and for sleep its minutes per
stage too (`Store.delete_source`): its
readings go to the change log in full, its series as an hour count.

### No data loss

- **Every raw sample is kept** with its exact timestamp. Block encoding is
  lossless. Rollups are added next to the raw data, never in its place, until
  the user compresses the past (section 8).
- **Each metric keeps its real precision.** Values are stored as integers in the
  metric's resolution, declared per series (bpm, %, ms as is; temperature in
  hundredths of a degree). Nothing is rounded silently to fit a narrower type.
- **No automatic purge.** Deletion exists only as an explicit action (a wrong
  reading, recorded in `changes`; a whole person or everything, which also
  removes what `changes` holds about them). Reattribution to
  another person is recorded the same way.
- **Durability**: WAL mode, each block and each batch of measurements written in
  one transaction. The integration implements HA's backup hooks
  (`async_pre_backup` / `async_post_backup`) to checkpoint and pause writes, so a
  backup never captures a half-written file. Samples arriving during the pause
  are buffered in memory and written after.
- A block of the current hour is rewritten as samples arrive; samples are also
  buffered so an HA restart loses at most the unflushed seconds.
- All database work runs in the executor, never in the event loop.

### Copies

Apps forward readings to each other (Withings and Google Health to Apple
Health), so one reading can arrive through two paths. A copy is dropped when it
arrives, without asking; two devices measuring the same thing are not copies
and are both kept.

- **Spot readings** (weight, blood pressure, temperature...): a reading at most
  5 minutes from one of another origin, and equal to it (1 % plus the metric's
  resolution), is not stored (`Store._copy_of`). Measured on ten years of one
  person's data: no two different readings ever matched this way.
- **Dense series**: the same family (section "Sources") in the same hour is
  the same device through two paths; the hour with more samples stays and the
  other is dropped (`Store.add_samples`), counted in `changes`. Sample values
  alone cannot tell: an iPhone and a watch log the same "1 floor" at the same
  second hundreds of times.
- **Daily values** (a day's steps, a night's sleep) of two origins compete; both
  stay.
- `Store.drop_copies` ran once on existing data when this replaced the
  per-pair rules users set by hand before 0.2.1.

Minute means (`rollups_minute`) are written only for hours with more than 120
samples. An Apple Watch measures every few minutes, so for it they copied each
sample; dropping them halved the real database (28 to 13 MB).

## 6. Linking integrations already installed

Local Health finds health data that other HA integrations already expose,
proposes it, and once the user accepts, collects it (`collector.py`).

1. **Detect**, at setup and whenever HA adds an entity, from the entity
   registry. Entities are grouped by config entry.
2. **Recognise** health entities (`core/discovery.py`): a table of known
   integrations keyed on the end of the entity's `unique_id`, the longest match
   winning; otherwise a weight in kg or lb, or a value in bpm. Units are
   converted to the metric's canonical unit.
3. **Propose**: one persistent notification per new config entry, and the
   panel's Integrations page. Nothing is collected before the user picks a
   person and links: health data from another account may belong to someone
   else.
4. **Backfill** at link time the raw states the recorder still holds (the last
   `purge_keep_days`, 10 by default).
5. **Collect**: the collector follows state changes of linked entities and
   writes each valid value with `source` = the integration's platform, across
   restarts, with no further action.

Limits:

- A polled integration only exposes what HA sees. Google Health is polled every 15
  minutes and gives daily totals and daily resting heart rate, not minute data.
  Fine-grained history comes from the importers (section 8).
- For third-party entities, `measured_at` is the HA state change time unless the
  entity carries a timestamp attribute that the mapping table knows. A value
  recognised as daily (a day's total, a night's sleep, a daily resting heart
  rate) is one row per day, dated at local midnight like Apple Health's daily
  summaries, so duplicate detection pairs the two. Day counters (steps, active
  energy, distance, floors) also keep every state as a sample of a dense series
  (person, metric, platform) flagged `running_total`: the total as the sensor
  showed it, so the day can be read hour by hour (`Store.counted_hours`, by
  differences). Imported counter series hold amounts over intervals instead. These
  counter series are detail only: the latest reading and the trend charts
  (`Store.latest`, `Store.dense_means`) leave them out and read the daily rows.
- Identical consecutive values do not produce a state change in HA, so they are
  not seen. Acceptable for daily totals; this is why first-party drivers emit
  events instead (section 7).

## 7. First-party drivers

Built-in drivers replace standalone device integrations. Everything about a device (discovery, pairing, person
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
- **Statistics**: each attributed measurement recomputes its hour from the
  store into an HA external statistic (`local_health:<person id>_<metric>`), so
  several devices measuring the same person feed one statistic. HA's own mean
  update would be wrong from the third reading of an hour. Collected and
  imported data do not write statistics.

Each attributed measurement fires `local_health_measurement` (person, metric,
value, measured_at, source) for automations and the logbook.

Adding new compatible hardware: the user brings the device in range, the
Devices page shows it, the pairing wizard pairs it, and the person mapping step
(device user slot to HA person) attaches it to a person. No YAML, no restart, no
other integration.

## 8. Imports and export

- **Apple Health** (`importers/apple_health.py`): the zip from
  the Health app, read without unzipping, `export.xml` stream-parsed (1.8 GB
  uncompressed on a real export). Mapping:
  - heart rate, steps, active energy, distance and floors go to dense series,
    one per app and device model (`apple_health/<sourceName>/<model>`, or
    `apple_health/<sourceName>` when the record names no model), rounded to the
    series resolution (`sample_scale`: finer than the daily value for the
    counters);
  - resting and walking heart rate, HRV (SDNN), SpO₂, respiratory rate,
    weight, body fat, lean body mass, BMI, height, VO₂ max, blood pressure, body
    temperature, sleeping wrist temperature and breathing disturbances become
    measurements, with `sourceName` and the model in `extra` (`app`, `device`);
  - steps, active energy, walking and running distance, floors and sleep are
    also summed per day, app and model; the daily row keeps the largest total,
    and is used only for days whose samples are gone, since day totals are
    counted from the series by the priority (section 5); a night belongs to the
    day one wakes up;
  - records repeated inside a correlation or a workout are skipped;
  - every other record type, workouts and activity summaries are counted, not
    stored: the counts go with the import result (`skipped`) and the panel
    lists them. Measured on a real export: 3.2 M records left out, mostly
    basal energy, walking metrics and sound exposure; the store is 20 MB after
    a full import, in 23 s.
  Sleep stages (core, deep, REM, awake, and in-bed time as `inbed`) of every
  app go to `sleep_stages` (person, night, origin, start, end, stage), replaced
  per night and app on each import. Reading picks, per night, the best-ranked
  source with stages (section 5); in-bed time is stored, not shown. Other record
  metadata (motion context and the like) is not kept.
  Imports before 0.2.1 did not read models: the migration renames their series
  and stages to `apple_health_legacy/<sourceName>`, and the next import
  removes them within the span it covers again.
- **Google Health** (`importers/google_takeout.py`): a Google Takeout zip,
  one folder of monthly CSV files per data type, read without unzipping. Every
  row names its data source, which becomes the origin `google_takeout/<data
  source>`; the importer records its family and kind before the first sample,
  so series of one family share hours from the start: a tracker is a device
  (`Google <name>`), the Google Health app counts as the tracker when only one
  is paired (`PairedDevices.csv`), `<name> Health Kit` is a relay from Apple
  Health (an app, or the phone for `Phone`). Heart rate, SpO₂, skin
  temperature, HRV and the counters go to series (a counter row is a minute);
  relayed spot readings go to measurements, where copies are caught; daily
  files, per-minute amounts summed per local day and sleep (newest algorithm
  per night) go to daily rows and `sleep_stages`. Calories days whose minutes
  are all alike are basal-rate filler and are dropped. Every other CSV is
  counted by lines. Measured on a real export: 28 s, the same with a reimport.
- **Upload**: the panel posts the raw zip to `/api/local_health/import?format=`
  (`apple_health` or `google_takeout`, admin only), streamed to a temporary
  file. HA's `file_upload` is not used: it caps
  files at 100 MB and a Takeout export is several hundred.
- Imports run as a background job with progress in the panel
  (`local_health/import/subscribe`) and are idempotent (deduplication by `id`).
  The last one is recorded in `settings` (`import_<format>`: date, person,
  counts) and shown in the settings list. Readings that also come from an
  integration are dropped as copies or ranked by the priority (section 5).
- **Export** (`transfer.py`, `GET /api/local_health/export`, admin only):
  - `format=csv`: a zip of `persons.csv`, `measurements.csv` and `samples.csv`,
    for everyone or one person, canonical units, times in ISO 8601 UTC. CSV
    rather than JSON: it opens in any spreadsheet, and a 1 Hz series stays a
    flat table. Measured on the real Apple import: 1.7 s, 4.8 MB zipped (79 MB
    of CSV).
  - `format=sqlite`: a consistent copy through SQLite's backup API, taken while
    the store keeps running.
- **Restore** (`POST /api/local_health/restore`, admin only): the body is
  written next to the store as `health.db.restore.part`, checked
  (`check_backup`: `quick_check`, a known `user_version`, the core tables) and
  renamed `health.db.restore`; the entry then reloads, and setup swaps the
  files before opening the store (`put_restore`), the current one, WAL
  included, becoming `health.db.bak`. Migrations bring an older file up to
  date as it opens.
- **Data page** (`local_health/data`, `data/compress`, `data/delete`): size
  per person, metric and origin (block bytes, and measurement rows at about
  80 bytes besides their id and extra), the last year's growth, and two
  reducing actions, each followed by `VACUUM`:
  - compress (`Store.compress`): before a date, a day counter keeps one sample
    per block, an amount summed from the first start to the last end, a
    running total at its last state, so the hours it covered stay covered;
    other series lose their blocks and keep `rollups_hour`; minute rollups go.
    `compressed_before` is stored: `add_samples` ignores anything older, and
    `refresh_totals` leaves the day totals before it as counted from the full
    detail. Measured on ten years of one person: 2.5 s, 90 MB to 36 MB, no day
    total changed;
  - delete a person or everything; refused while a device subentry maps
    readings to that person; the entry reloads after, since the collector and
    sensors hold persons and links.

## 9. Panel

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
- **Person page**: a day picker at the top, a personal band, then *The day*,
  *Trends* and *Pinned*. *Trends* (`local_health/trends`, `Store.trends`,
  rule in `core/trends.py` and docs/src/content/docs/guides/trends.md) lists the metrics whose last 3
  measurements all left the range of the 7 before; their tiles carry an arrow
  everywhere. `local_health/day` returns one local date of a person: its
  readings, the mean of each dense series that day (HRV or SpO₂ from an
  import, where no spot reading exists), the night that ended that morning,
  heart rate by hour, and the
  mean of the daily metrics over the seven days before. The picker's date
  drives the whole page; the band reads that day from it: a
  sentence built from fixed rules (night length, steps against that mean,
  the latest blood pressure category, a fever), the sleep score or else the
  night's length inside its ring, up to four key readings (blood pressure,
  weight, temperature, SpO₂, HRV) laid out one row, two by two or one per line
  so none is left alone, and three metrics against the week. *The day* reads the
  selected date the same way, so a day's total is only ever shown as that
  day's. Its night and activity cards keep the same zones whatever the day
  holds (a "–" or an empty chart where a value is missing), so they keep one
  size from day to day. *Pinned* shows the pinned tiles grouped by theme
  (`GROUPS` in `readings.js`) over the chosen period; daily metrics show there
  as one bar a day, a week past nine weeks. A theme's first tile is drawn
  larger. *All data* (`/person/<id>/all`) shows every tile the same way, each
  with a pin; only the shown tiles' series are requested. Pins are saved in HA
  user data (`frontend/set_user_data`, key `local_health`), shared by every
  person, `DEFAULT_PINS` until the user pins their own.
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
  - *Imported files*: Apple Health and Google Health, each with the date of its last import.
  - *Your data*: export (CSV or SQLite).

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

## 10. Migration from ha-braun-ble

Local Health replaces the standalone `ha_braun_ble` integration.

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
the old events need updating.

## 11. Non-goals

- No cloud, no vendor account, no telemetry.
- Not a medical device, no diagnosis. 
- No reimplementation of third-party integrations (Google Health, Garmin): they
  are linked, not replaced.
- No writing to device firmware (scope policy).

