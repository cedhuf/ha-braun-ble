# Changelog

## 0.3.0

### Fixed

- **Attributing a measurement takes one click again** ([#4](https://github.com/cedhuf/ha-local-health/issues/4)). Two store methods removed as dead code in 0.2.1 were still called: attributing a reading failed after storing it, so the panel did not update, statistics were not written and the ThermoScan was not told the reading was received. The sources of a measurement page were empty for the same reason. Thanks to [@DariBer](https://github.com/DariBer), who found the cause and tested the fix on their ThermoScan.
- A supported device in range is offered under **Discovered** again once Local Health is set up.
- **Google Health sleep** is dated by the end of the session, not by when Home Assistant saw it: a restart no longer files last night again under today. A day's sleep is the sum of its sessions, naps included; a night synced while still asleep is counted once.
- The attribution buttons stay available and say when nothing is waiting, instead of showing as unavailable.

### New

- **Terraillon Color Connect scale** (experimental): weight, heart rate and BMI per person, impedance as a disabled sensor. The scale recognises up to 8 people by their weight, keeps weighings made out of range and sends them at the next session. It needs each person's height, birth date and sex.
- **Settings > People**: every person of the household, their link to a Home Assistant person, their body profile (height, birth date, sex), where their measurements come from, and deletion with their data, export offered first. Guests can still be added from a device's setup, so the integration keeps working without the panel.

### Faster

- The panel opens without waiting for everything: each part shows as its data arrives, a page seen before shows at once and then refreshes, pages fade into each other and charts fade in.
- The panel's code is served compressed (about 230 KB instead of 820 KB).
- Opening the panel no longer reads every stored hour of every series; long charts and trends rank sources from memory. On a 126 MB database, the latest values went from 100 ms to under 1 ms on a dual-core host.
- A burst of updates (a scale sending stored weighings, several sensors at once) reloads the panel once.

## 0.2.1

> [!IMPORTANT]
> **Make a Home Assistant backup before updating.** Coming from Braun Health BLE, the first start moves your devices over and then deletes the Braun Health BLE entries.

> [!WARNING]
> **Work in progress, early stage.** Braun Health BLE is becoming Local Health. If you only want your Braun devices as before, turn the panel off in the integration's options (**Configure**): Local Health then works like Braun Health BLE did, with device sensors and notifications only.
>
> If you would rather have Braun Health BLE stay a simple integration of its own, tell me in the issues. Maintaining two integrations is a lot of work, though, and so far I see no good reason not to upgrade.

**Braun Health BLE is becoming Local Health**: one integration that keeps your household's vitals in Home Assistant, with a real history and no time limit, from its own devices and from your other health integrations, in a sidebar panel.

Braun Health BLE kept hourly averages and the last reading; every individual measurement was lost. Local Health stores each one.

### Before installing

- **Make a Home Assistant backup.** On first start, Local Health imports your Braun devices and then **deletes the Braun Health BLE entries**. There is no going back without the backup.
- Once Home Assistant has restarted, a repair asks you to remove Braun Health BLE in HACS. It no longer appears under Settings > Devices & services, which is expected.

### What moves over

- Each Braun device, with its keys (no new pairing), its people, its A/B buttons, its notified phones and its pending measurements.
- Entity ids stay the same, so dashboards and automations using them keep working.
- Long-term statistics are copied to `local_health:<person>_<metric>`; *Statistics graph* cards that used the old `ha_braun_ble:` ids need updating. They are also copied into the Local Health database, one reading per hour.
- People become Local Health people, linked to their Home Assistant person when they had one.

### What changes

- Events are now `local_health_measurement`, `local_health_attribution`, `local_health_ignored` and `local_health_failed_reading`. Automations listening to `ha_braun_ble_*` events need updating.
- The service is now `local_health.sync`.
- Devices are added, configured, turned off and removed from the Local Health panel (or the integration page). A device in range still shows under Discovered.

### New

- **Sidebar panel**: the household's latest measurements, a page per person, first-run setup.
- **Health integrations**: Local Health finds health sensors of Withings, Google Health and others, and keeps the ones you link, with what the recorder still holds.
- **Local storage**: a SQLite database in your configuration folder, included in Home Assistant backups.

Please report anything odd in the issues, with the logs filtered on `local_health`.

### Changes during the beta

#### Since 0.2.1b8

- Trends read a sensor's readings after an imported series stops, such as HRV.
- Deleting a sleep source in **Order of sources** also deletes its minutes per stage.
- **Heart that day** names the HRV it shows: RMSSD when the day has it, else SDNN.

#### 0.2.1b8

- A day's heart rate is drawn on the 24 hours of the day: an hour alone no longer fills the chart.
- A Google Takeout import leaves out the SpO₂ minutes at exactly 50 %, which Fitbit writes when it could not measure. The minutes already imported stay.

#### 0.2.1b7

- A past day shows the HRV, SpO₂ and other values an import stored hour by hour, as that day's mean.

#### 0.2.1b6

- An import keeps going when Local Health reloads (a device added, an option changed); deleting data waits for the import to finish.
- A step, distance or energy total that a source corrects down a little no longer counts the day twice.
- The README says the panel is open to every Home Assistant user.
- The day picker sits at the top of a person's page, keeps one width, and the whole page follows the chosen day.
- A person's page shows **Trends** (the metrics whose last 3 measurements are all above or below the 7 before, see docs/trends.md) and the charts you **pinned**; **All data** shows every chart, each with a pin. Editing the tiles' order is gone; existing layouts are not carried over.
- **Order of sources** opens folded, showing each metric's first source, and counts a metric only when you open it. Moving a source recounts only that metric. A bin deletes what one source recorded of one metric.

#### 0.2.1b5

- Active zone minutes, active time and sedentary time count once a day, from the first source in the order, like the other daily values.
- Sleep stages that last no time (some apps write them) are not stored.
- The import page says what happens to data left out: ask for it, then import the same file again once a version keeps it.

#### 0.2.1b4

- Import Google Health (Fitbit) from a Google Takeout export: heart rate, SpO₂, skin temperature and HRV every sample, steps, distance, floors and energy per minute, daily values, readiness and cardio load (new), and sleep with its stages and score.
- The Order of sources and Data pages no longer reload, and blank out, on every state change in Home Assistant.
- Pages show placeholder lines while they load, instead of "Loading...".
- After a compression, the Data page no longer offers to compress the same months again.
- After deleting a person, the Data page selects another person instead of "everything".

#### 0.2.1b3

- Order of sources: each source's kind (device, phone, app) can be corrected when the default guess is wrong; an importer, not a list of brands, says which devices are phones.
- Resting and walking heart rate show one value a day, from the first source in the order, instead of one per source.
- Settings, Data: the database's size per person and measurement, restore a downloaded backup (the current one is kept as health.db.bak), compress the past (hourly summaries before the last months; charts and totals unchanged), and delete a person or everything. See docs/data.md.
- When two devices count the same thing (a watch and a phone counting steps), each day now counts once, the way the Apple Health app does: in each hour, the device that ranks first counts, the other only fills the hours it missed. Charts, averages and the day's figures used to mix every source or take the largest. Heart rate takes one source per hour, a night's sleep one source per night. A device first, then a phone, then an app; Settings, Order of sources, shows which measurements several sources share and changes the order.
- Readings that arrive twice through two apps are now kept once, without asking: a weighing from Withings and the same weighing relayed by Apple Health, or the same device's heart rate through two apps. The **Clean up duplicates** page and its rules are gone: it also paired readings that were not the same (a day's steps from two different devices), and asked about each pair. Copies already stored are removed once after updating; the change log keeps them.
- Apple Health: each reading now keeps the device that measured it, not just the app that wrote it. One app can stand for several devices (Withings wrote for a scale, a bed sensor and an estimate from the phone), and the same device can show up under several names (a phone renamed, two watches in a row). Steps, energy, distance and floors also keep the time span each was counted over. This is the groundwork for choosing which source counts. **Import your Apple Health export again** after updating: what earlier imports stored is replaced as the new import covers it.
- A person's page no longer opens with its top card across the whole width before shrinking beside Today: the page waits for the day to load, and switching person no longer shows the previous one's day for a moment.
- Withings and Google Health: most of what the integrations expose is now kept. Night details (time in bed, time to fall asleep, heart rate, HRV and breathing at night, snoring, times woken), total energy, elevation, time by activity level, active zone minutes, water and food, body water and vascular age. They show up on the home page as new measurements to keep.
- Withings blood pressure, SpO₂, body and skin temperature, height and VO₂ max were never read; they are now.
- The home page no longer slides sideways on a phone: the Recently strip overflowed the page edges by a few pixels.
- The Heart card keeps the same size every day, with a dash for a missing value and a note when there is no heart rate through the day.
- On the day clocks go back, the Heart card shows all 25 hours.

#### 0.2.1b2

- The panel no longer slides sideways or past its edges on a phone: it stays in place like Home Assistant's own pages and only its content scrolls.

#### 0.2.1b1

Numbered 0.2.1 so that GitHub, HACS and the release badge list it above 0.2.0b9; it replaces 0.2.0b10, which was withdrawn.

- No more empty space above the panel's header in the mobile app (Home Assistant 2026.8 and later pad custom panels for the status bar, on top of the panel's own padding).
- Setup dialogs show their bulleted and numbered lines as real lists.
- **Same layout every day**: the night card keeps its stage zone, legend and three night readings whether the night has a timeline, only totals or nothing, so it no longer changes size from one day to the next. The personal band lays its key readings out one row, two by two or one per line, never leaving one alone, and the Today card spreads its rows to match.
- **Activity trends fixed**: since 0.2.0b8 the steps, energy, distance and floors charts mixed hourly detail with daily totals, and the latest steps could show one sample instead of the day's total.

#### 0.2.0b9

- **Panel can be turned off**: in the integration's options (**Configure**). Without it, Local Health works like Braun Health BLE did: device sensors and notifications, devices added from the integration page. Readings are still kept in the local database.
- **The day's night and activity cards keep their size** from one day to the next; a missing night says so, missing activity shows as dashes and an empty chart.
- **Trend cards fill their space**: charts take the card's height, rows stay full whatever the number of cards, and a card without a chart says why (no reading, or a single one, over the period).
- **Personal band**: the latest blood pressure, weight, temperature and SpO₂ run across the card under the sentence, and the sleep ring scales its number and label to its own size, so a long value no longer spills out.
- **One page per source** in [docs/sources](https://cedhuf.github.io/ha-local-health/sources/): what Local Health keeps from Apple Health, Withings and Google Health, and what it does not keep yet.

#### 0.2.0b8

- **Person page redesigned**: a personal band with the day in one sentence, last night's score and today against the week; *The day*, which goes back one day at a time (night, activity, heart hour by hour); and *Trends*, grouped by theme, where the period applies.
- **Nothing dropped from Apple Health's activity and sleep**: steps, active energy, distance and floors are kept sample by sample for every app, heart rate keeps the app it came from, and every app's sleep stages are kept, in-bed time included. Import your export again to fill in the past.
- **Steps hour by hour**: the day's activity card shows them, from the import or from the steps sensor of an integration, which is now kept at every change.
- **Daily readings** no longer show 12:00 AM in a metric's list.

#### 0.2.0b7

- **Person page in two parts**: *Last few days* (last night, the last seven nights, steps and other daily totals, always over a week) and *Measurements*, where the period applies. When Withings or Google Health give the night's stages but they are not added yet, last night's card says so.
- **Import page**: lists everything the import keeps.

#### 0.2.0b6

- **More from Apple Health**: lean body mass, BMI, height, walking heart rate, sleeping wrist temperature, breathing disturbances, and daily active energy, distance and floors. What the import leaves out is now listed at the end, with counts.
- **More from Withings and Google Health**: deep, light and REM sleep, time awake in the night, sleep score, apnea-hypopnea index, lean body mass, BMI, height, and daily active energy, distance and floors. Without a timeline, last night's card shows the split of stages these integrations give.
- **Duplicates of daily values found**: a value an integration gives per day (resting heart rate, SpO₂, sleep...) is now dated at midnight, like the same value imported from Apple Health, so the duplicate cleanup pairs them. Rows already stored move to midnight at the next update.
- **Fixes**: linking a sensor no longer adds a reading dated at the start of Home Assistant's history; importing an export that covers fewer years (a new phone, say) no longer deletes the older daily totals; a thermometer reading sent again after a lost connection no longer waits twice for a person; a second import is refused while the first file is still uploading.

#### 0.2.0b5

- **New home page and person page**: tiles with the latest value, a small chart and a one-line summary, the same on both pages. The home page shows what needs a look (a fever, a reading to attribute) and the latest readings of the household. Integrations with measurements left aside can be dismissed with *No thanks*.
- **Sleep stages**: an Apple Health import now keeps each night's stages (awake, REM, light, deep), shown as last night's timeline on the person page.
- **A page per measurement**: tap a chart on a person's page. Larger chart with the lowest, average and highest value, the sources of the readings, and every reading by day, with its details. Admins can delete a reading (or an hour of heart rate), with a few seconds to undo.

#### 0.2.0b4

- **Export**: Settings > Export downloads your data as CSV files (everyone or one person) or the whole SQLite database.
- **Clean up duplicates**: when an app shares its readings with another (Withings with Apple Health, Google Health with Apple Health), the same reading arrives twice. Settings > Clean up duplicates lists them per pair of sources; keep one side for a measurement or for all of them, or keep both. The copies are deleted (the change log keeps them) and a rule sets later ones aside, at import and from integrations.
- **Settings reorganised**: integrations, devices, imported files (with the date of the last import), then your data (clean up, export).
- **Smaller database**: minute means are now kept only for hours denser than two readings a minute. An Apple Health import drops from about 28 MB to about 13 MB, once, at the first start.
- **Apple Health import fix**: a night of sleep counted only from midnight, the evening part went to the day before. Import the same export again to correct it.

#### 0.2.0b3

- **Import from Apple Health**: Settings > Import > Apple Health. Choose the person and the zip exported from the Health app; the import runs in the background with its progress shown. Heart rate, resting heart rate, HRV, SpO₂, respiratory rate, weight, body fat, VO₂ max, blood pressure, temperature, steps per day and sleep per night. Importing the same export again adds nothing twice.
- **Heart rate on the charts**, shown as hourly means up to a month and daily means beyond.

#### 0.2.0b2

- **Charts on each person's page**: one chart per measurement, over 7 days, 30 days, a year or everything. Steps and sleep show one bar per day. *Edit* reorders or hides charts; the layout follows your Home Assistant user.
- **Settings reworked**: short lists of integrations and devices, with a page for each one.
- **Recognised integrations** are listed in [docs/sources](https://cedhuf.github.io/ha-local-health/sources/). To get another one recognised, open an issue first: the page explains why.
