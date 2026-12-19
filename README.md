<p align="center"><img src="assets/banner.png" alt="Local Health: every reading, kept, for the whole family. A person's page in the Local Health panel, with the night's score and the latest blood pressure, weight, temperature and SpO₂."></p>

# Local Health for Home Assistant

[![hacs_badge](https://img.shields.io/badge/HACS-Default-41BDF5.svg)](https://github.com/hacs/default)
[![GitHub Release](https://img.shields.io/github/v/release/cedhuf/ha-local-health?color=blue&include_prereleases)](https://github.com/cedhuf/ha-local-health/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

> [!WARNING]
> **Work in progress, early stage.** Braun Health BLE is becoming Local Health. If you only want your Braun devices as before, turn the panel off in the integration's options (**Configure**): Local Health then works like Braun Health BLE did, with device sensors and notifications only.
>
> If you would rather have Braun Health BLE stay a simple integration of its own, tell me in the [issues](https://github.com/cedhuf/ha-local-health/issues). Maintaining two integrations is a lot of work, though, and so far I see no good reason not to upgrade.

Sick of vendor apps that are bad or no longer maintained? Of handing your vitals to a vendor cloud that can shut down, or that won't let you export your data when and where you want? (We see you, Withings 👀) Go local first.

**Local Health** keeps your household's health measurements in Home Assistant, with no time limit ([documentation](https://cedhuf.github.io/ha-local-health/)):

- **Its own devices**, read over local Bluetooth: Braun ThermoScan 7 and 4 Connect thermometers, Braun ExactFit 5 Connect blood pressure monitor, Terraillon Color Connect scale, with more to come.
- **Your other health integrations** (Withings, Google Health and others): link their sensors and every value is kept, instead of what the recorder still holds.
- **A sidebar panel**: the whole family on one board, a page per person with a chart for each measurement, readings to attribute. It can be turned off in the integration's options.
- **Your data, in and out**: import years of history from Apple Health or Google Health (Fitbit), with readings that arrive twice through two apps kept once, export everything as CSV or as the whole database.

Integrations Local Health recognises today are Withings and Google Health, plus weight and heart rate sensors from any integration: see [Sources](https://cedhuf.github.io/ha-local-health/sources/), one page per source with what is kept and what is not yet. To add another one, open an issue first, the page explains why.

Classic integrations keep only what the recorder keeps. Braun Health BLE itself stored hourly averages and the last reading: every individual measurement was lost. Local Health stores each one, in a local SQLite database included in your Home Assistant backups.

### Coming from Braun Health BLE

Make a Home Assistant backup first. On the first start, Local Health takes over your Braun devices, then deletes the Braun Health BLE entries:

- devices keep their keys (no new pairing), their people, A/B buttons, phones and pending readings;
- entity ids stay the same;
- long-term statistics move to `local_health:<person>_<metric>` (update *Statistics graph* cards that used the old `ha_braun_ble:` ids);
- events become `local_health_measurement`, `local_health_attribution`, `local_health_ignored`, and the service `local_health.sync`.

A repair then asks you to remove Braun Health BLE in Marketplace.

Braun Health BLE itself, as it was at 0.1.21, stays on the [`braun-health-ble`](https://github.com/cedhuf/ha-local-health/tree/braun-health-ble) branch. It gets no new work.

---

## 🩺 Supported Devices

| Model | Device Type | Status | Contributors |
|---|---|---|---|
| **Braun ThermoScan 7+ Connect (`IRT6575`)** | Ear Thermometer | ✅ Full Support | [7 people](CONTRIBUTORS.md#braun-thermoscan-7-connect-irt6575) |
| **Braun ThermoScan 4 Connect (`IRT3575`)** | Ear Thermometer | 🧪 Untested | Nobody yet |
| **Braun ExactFit 5 Connect (`BUA6350`)** | Blood Pressure Monitor | 🧪 Experimental | [1 person](CONTRIBUTORS.md#braun-exactfit-5-connect-bua6350) |
| **Terraillon Color Connect (`FI2319LB-C`)** | Scale | 🧪 Experimental | [1 person](CONTRIBUTORS.md#terraillon-color-connect-fi2319lb-c) |

Everything stays local: direct Bluetooth, or any ESPHome Bluetooth proxy, and no vendor account. Each reading reaches Home Assistant within a second, the thermometer's clock is kept right, and failed readings (`LO`, `HI`, error screens) are logged instead of filed.

> Have another health device? The [Contributing Guide](CONTRIBUTING.md) explains how to add a model, and the [forum thread](https://community.home-assistant.io/t/braun-thermoscan-exactfit-over-ble-looking-for-testers/1028728) is the place to say how it went.

---

## 📦 Installation

In Marketplace (HACS before 2026.11), download **Local Health** (formerly Braun Health BLE), or update it if Braun Health BLE is installed. Restart Home Assistant, then add **Local Health** under **Settings** -> **Devices & services**.

Manual installation: copy `custom_components/local_health` from a [release](https://github.com/cedhuf/ha-local-health/releases) into `<config_dir>/custom_components/`, then restart.

---

## 🔄 Adding a Device

Open the **Local Health** panel, then **Settings** (cog, top right). A supported device in range is listed with an **Add** button, and Home Assistant also shows it under **Discovered**. **Add a device** works for one not seen yet.

> [!IMPORTANT]
> A ThermoScan **must** be put into pairing mode from the **powered-off** state: hold the power button for about 5 seconds until the display turns **blue** with **`bt`** flashing. Then type the 6-digit PIN it shows.

The last step asks who uses the device and which phones to notify. **People and phones** changes that later.

---

## 👨‍👩‍👧‍👦 People & Attribution

A thermometer does not know who is being measured, so each reading waits to be attributed. It is stored right away; attributing it only files it under someone.

- **On your phone**: each new reading sends a notification such as *"36.7 °C measured 11/10 13:35. Who was it for?"* with one button per person and **Ignore**. Android shows three buttons at most.
- **In the panel**: readings to attribute are at the top of the home page.
- **On the device page**: **Assign to <name>** and **Ignore pending measurement** apply to the oldest waiting reading.

To skip attribution, choose a person to receive every reading. On a blood pressure monitor, a **button (A or B) with a name** sends its readings straight to that person, and a button without one asks; **Always ask** asks every time.

Each person gets per-device sensors (latest reading) and long-term statistics `local_health:<person>_<metric>`, dated at the real measurement time, shared by every device that measures them.

Events for automations: `local_health_measurement`, `local_health_attribution`, `local_health_ignored`, `local_health_failed_reading`.

---

## 📈 Charts

The home page shows what needs a look (a fever, a reading waiting for a person), the household's latest readings, and the first measurements of each person as tiles: latest value, a small chart of the last 30 days, and its average or change.

Each person's page opens on the day in one sentence, last night's score, the latest blood pressure, weight, temperature and SpO₂, and today's steps, energy and resting heart rate against the week. The day picker at the top goes back one day at a time, and the whole page follows it. **The day** shows that night in sleep stages (from an Apple Health import, or the split Withings and Google Health give), that day's activity, and its heart rate hour by hour. **Trends** shows the metrics whose last 3 measurements are all above or all below the 7 before ([how](https://cedhuf.github.io/ha-local-health/guides/trends/)), with an arrow on their tiles. **Pinned** shows the charts you pinned, grouped by theme (heart, body, activity, sleep, breathing and temperature, food and water) over 7 days, 30 days, a year or everything. **All data** shows every chart the same way, each with a pin; pins follow your Home Assistant user and apply to every person.

<p align="center"><img src="assets/person.png" alt="A person's page: the personal band with the sleep score and key readings, then the day with the night in sleep stages, activity with steps hour by hour, and heart rate hour by hour." width="800"></p>

<p align="center"><img src="assets/trends.png" alt="The Trends and Pinned sections of a person's page: weight rising, temperature falling, and the pinned charts over 30 days." width="49%"> <img src="assets/person-mobile.png" alt="The same person's page on a phone." width="20%"></p>

Tap a chart to open that measurement: a larger chart with the lowest, average and highest value of the period, where its readings came from (each source with its count and time span), and every reading, newest first, grouped by day. Tap a reading for its details (source, device, when it was received); admins can delete it, with a few seconds to undo. Heart rate is listed hour by hour, and an hour can be deleted the same way. Every deletion is kept in the change log.

---

## 📥 Importing Apple Health

On the iPhone, open **Health**, tap your picture, then **Export All Health Data**, and keep the zip. In the panel, open **Settings** > **Imported files** > **Apple Health**, choose the person and the file, then **Import**. It runs in the background and shows its progress; the settings page then shows the date of the last import.

Imported: heart rate, resting heart rate, walking heart rate, HRV, SpO₂, respiratory rate, weight, body fat, lean body mass, BMI, height, VO₂ max, blood pressure, body temperature, wrist temperature and breathing disturbances during sleep, steps, active energy, walking and running distance and floors climbed (every sample, so a day reads hour by hour), and sleep per night with the stages of every app, in-bed time included. Everything else in the export (walking speed and steadiness, sound exposure, workouts, activity rings...) is left out, and the import page lists it with counts; open an issue if one of them matters to you ([full list](https://cedhuf.github.io/ha-local-health/sources/apple-health/)). Importing the same file again adds nothing twice, so a newer export with your whole history only brings what is new; steps and sleep are recomputed from it. A reading edited in the Health app after an import comes back as a new one, next to the old value. Imported data is not added to Home Assistant's long-term statistics yet.

## 📥 Importing Google Health (Fitbit)

On takeout.google.com, select only your Google Health (Fitbit) data and export it as a zip. In the panel, open **Settings** > **Imported files** > **Google Health**, choose the person and the file, then **Import**.

Imported: heart rate, SpO₂, skin temperature and HRV (every sample, except the SpO₂ minutes Fitbit could not measure, which it writes as 50 %), steps, distance, floors and active energy per minute, resting heart rate, readiness, cardio load, respiratory rate, weight, height, temperature, wrist temperature at night, active minutes and active zone minutes, total energy on the days a tracker measured, and sleep per night with its stages and score ([full list](https://cedhuf.github.io/ha-local-health/sources/google-takeout/)). What Apple Health passed on to Google Health comes along, as sources of their own. Measured on a real export (six months of Fitbit Air, 6.6 million heart rate samples): 28 s.

Local Health is still in development, and what it keeps grows with each version. If something an import leaves out matters to you, open an issue; once a version keeps it, importing the same file again adds only what is new. Keep your export files: they are also a backup of your history.

If some of these apps also reach Home Assistant through their own integration (Withings, Google Health), see the next section.

---

## 🧹 Readings that arrive twice

Apps share their readings with each other: Withings sends your weight to Apple Health, Google Health sends SpO₂ there too. Import Apple Health while Withings is linked, and the same weighing arrives twice. Local Health keeps one: a reading equal to another one from a different app, less than 5 minutes apart, is a copy and is not stored. For heart rate and other series, the same device reached through two apps keeps its most detailed hours. Two different devices measuring the same thing (your watch and your phone counting steps) are not copies: both are kept, and **Settings** > **Your data** > **Order of sources** decides which one counts, the way the Apple Health app does. The bin next to a source there deletes what it recorded of that metric only; importing the same file again brings it back.

---

## 💾 Your data

The panel is open to every Home Assistant user, as a household app: anyone with an account on your Home Assistant can see everyone's readings. Changes (linking, deleting, importing, restoring) need an administrator.

In the panel, **Settings** > **Your data** > **Data**: download, restore, see what takes the space, compress the past, delete a person or everything. Local Health keeps everything by default; each of these actions is explained in [Your data](https://cedhuf.github.io/ha-local-health/guides/data/). Download the database before any of them: they cannot be undone.

- **Open format (CSV)**: a zip of CSV files for everyone or for one person, readable in any spreadsheet: `persons.csv`, `measurements.csv` and `samples.csv` (dense series such as heart rate, with the duration a sample was counted over when it has one). Values are in standard units, times in ISO 8601 UTC.
- **Full backup (SQLite)**: a consistent copy of the whole database, history of corrections included. Home Assistant backups already include it.

### Sending readings to Apple Health

The other direction: see [Temperatures to Apple Health](https://cedhuf.github.io/ha-local-health/guides/apple-health-shortcuts/) to log temperatures into the iOS Health app with Apple Shortcuts.

---

## 🔬 Protocol & Technical Documentation

What is known about each device, with captured bytes and evidence levels:

- [ThermoScan 7+ Connect (IRT6575)](https://cedhuf.github.io/ha-local-health/devices/irt6575/): supported.
- [ExactFit 5 Connect (BUA6350)](https://cedhuf.github.io/ha-local-health/devices/bua6350/): experimental.
- [Sources](https://cedhuf.github.io/ha-local-health/sources/): for Apple Health, Withings, Google Health and any other integration, what Local Health keeps and what it does not keep yet.
- [Scope policy](https://cedhuf.github.io/ha-local-health/devices/scope-policy/): what the integration will not do, such as firmware updates.
- [Architecture](ARCHITECTURE.md): how it is built and why: storage, model, sources, drivers.
- [Changelog](CHANGELOG.md).

---

## 🤝 Contributing

Contributions are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines on submitting pull requests and adding support for more health devices.

## 📄 License

This project is licensed under the [MIT License](LICENSE).
