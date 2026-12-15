---
title: "Your data"
---
Local Health keeps every reading in one SQLite file, `local_health/health.db`
in the Home Assistant configuration folder. Nothing leaves it unless you
download it. Home Assistant backups include it.

Everything in this page is in the panel, **Settings** > **Your data** >
**Data**, for administrators.

## Keep everything, choose when reading

Local Health keeps everything each source recorded, so nothing is lost by a
choice made too early. Only readings that are plainly the same are stored once
(see [Readings that arrive twice](#readings-that-arrive-twice)).

When several sources measured the same thing at the same time, for example a
watch and a phone counting steps, both are kept, and the reading decides which
one counts. **Order of sources** lists, per person, the measurements that
several sources recorded, each with the source that counts first. Open one to
see how often its sources overlap and to reorder them:

- A **day counter** (steps, distance, active energy, floors) counts, in each
  hour, the first source that counted anything in it; the next ones only fill
  the hours it missed. This matches the totals of the Apple Health app.
- **Heart rate** takes the first source of each hour.
- **Sleep** and other once-a-day values take the first source of each day or
  night.
- **Spot readings** (a weighing, a temperature) are never ranked: two
  weighings are two events.

By default a device ranks before a phone, and a phone before an app. The kind comes from the import (Apple Health says which device is an iPhone) or from the integration, and can be corrected next to each source. Changing
the order recounts that measurement's whole history; the CSV export and a
measurement's list of readings always keep every source.

The bin next to a source deletes everything it recorded of that measurement,
and for sleep its minutes per stage too. Other measurements and other sources
stay. It cannot be undone, and importing the same file again brings the
readings back.

## Size

**Size** shows the file, what each person and the largest measurements take,
and how much the last twelve months added. As a guide, one person's ten years
of Apple Health (watch, phones, scale, sleep monitor) take about 37 MB.

## Download

- **Open format (CSV)**: a zip of CSV files for everyone or for one person.
- **Full backup (SQLite)**: a consistent copy of the whole file, taken while
  Local Health keeps running. Keep it somewhere safe before compressing,
  deleting or restoring.

## Restore

**Restore a backup** takes a file downloaded with **Full backup**. It is
checked first (that it is a SQLite file, not damaged, and a Local Health
database of a known version); a file that fails is refused and nothing
changes. A file that passes replaces the current database when Local Health
restarts, which it does on its own. The current database is kept next to it
as `health.db.bak` (only the last one: a second restore replaces it). An older
backup is brought up to date when it opens.

To undo a restore, restore `health.db.bak` the same way, after downloading it
from the Home Assistant host.

## Compress the past

Heart rate every few seconds and steps every few minutes are most of the
file. **Compress the past** keeps every sample of the recent months you choose
and, before that, only one summary per hour and source:

- Charts, averages, hourly heart rate and the day totals of those days do not
  change.
- The minute by minute detail of those days is gone, and so is the detail a
  later change of the order of sources would need: day totals before the
  compression date stay as they were counted, and a new order applies only
  after it.
- An import of the same period later adds nothing back.

The page says how much it frees before you confirm. On one person's ten years
of Apple Watch, compressing everything older than a year took the file from
90 MB to 36 MB.

## Delete

**Delete** removes a person and everything recorded about them (readings,
series, sleep, links to Home Assistant entities, their order of sources and
the history of corrections that mention them), or every person at once.
Settings, devices and imports history stay. A person a device still sends
readings to is refused: remove them from the device first. Local Health
restarts afterwards, and the space is given back to the disk.

A person linked to a Home Assistant person comes back, empty, with that
person's next reading.

## Readings that arrive twice

Apps share their readings with each other: Withings sends your weight to Apple Health, Google Health sends SpO₂ there too. Import Apple Health while Withings is linked, and the same weighing arrives twice. Local Health keeps one: a reading equal to another one from a different app, less than 5 minutes apart, is a copy and is not stored. For heart rate and other series, the same device reached through two apps keeps its most detailed hours. Two different devices measuring the same thing (your watch and your phone counting steps) are not copies: both are kept, and **Order of sources** decides which one counts.
