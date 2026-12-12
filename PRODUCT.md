# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Home Assistant custom integration (Python). The panel is a Svelte 5 app compiled
into one web component, charts with ECharts, built bundle committed in the
repository so HACS installs need no build. Decided with Cédric on 2026-12-12.

## Users

- **The HA admin, at setup**: installs Local Health, links existing health
  integrations, pairs devices, manages persons.
- **A family member, daily check**: has just taken a measurement (temperature,
  blood pressure, weight) and wants to see it and its trend, often on a phone,
  in the HA companion app or the standalone PWA.
- **A parent with a sick child**: follows a fever over a night or a few days,
  quickly, possibly half awake, in the dark.
- **A patient before or at a doctor visit**: shows or exports a history (blood
  pressure protocol, weight) to a doctor.

## Product Purpose

Keep every health measurement of a household locally and permanently, in Home
Assistant, without the loss HA's recorder imposes and outside proprietary
platforms (Apple Health, Google Fitbit, Garmin, Withings). Success: a person
opens the panel and sees their real readings, complete and exact, in seconds.

## Positioning

The only HA integration that combines permanent raw storage, direct Bluetooth
device drivers (Braun ThermoScan and ExactFit first, an open bracelet later) and
automatic collection from health integrations already installed. Every reading
stays on the user's own hardware.

README pitch, draft kept for the public README (Cedric, 2026-12-12): "Sick of
bad and unmaintained vendor apps, or of giving your data to vendor clouds that
can shut their servers or stop you exporting your data when and where you want?
Go local first with Local Health!"

README argument to put forward: classic integrations keep only what the
recorder keeps. ha-braun-ble stored hourly averages in long-term statistics and
the last reading; every individual measurement was lost. Local Health keeps each
measurement, with no time limit.

## Operating Context

- Opened from the HA sidebar, the HA companion app on phones, or a standalone
  PWA served by the integration.
- Measurements arrive from devices in range, from linked integrations, and from
  imports (Apple Health, Google Takeout).
- Blood pressure follows the French home protocol ("règle des 3": three readings
  morning and evening, three days in a row); the panel shows protocol averages.

## Capabilities and Constraints

- Pages planned: person overview (home), metric detail with raw points, blood
  pressure protocol view, sources, devices, import and export.
- Several persons per household, including people without an HA account.
- Must handle dense series (1 Hz heart rate) through server-side rollups; the
  browser never receives years of raw samples.
- Must work on narrow screens first, and in light and dark mode.
- HA's internal web components are not a public API; the panel uses its own.
- The database is empty for now: phase 1 panel shows empty states only, no demo
  data.

## Brand Commitments

- Name: **Local Health**. Icon: `assets/icon.svg` (house, heart, ECG trace).
- Follow the user's HA theme (colors, dark mode) through HA's CSS variables.
- Not a medical device: no diagnosis, no interpretation of values.

## Evidence on Hand

No real measurements in the database yet, no screenshots, no user testimonials.
Do not fabricate any.

## Product Principles

1. Every reading is real and exact: never show an average where the user
   expects their reading, and always say when a value is aggregated.
2. Fast to the answer: the latest value of a person is one tap away.
3. Calm, not clinical: health data without alarm colors or judgment.
4. Local and private by default; nothing leaves the house.
5. Native to Home Assistant, but more pleasant than a dashboard.
