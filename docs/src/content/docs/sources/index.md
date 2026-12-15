---
title: "Sources"
sidebar:
  label: "Overview"
---
One page per source Local Health reads, each listing what it keeps today and what it does not keep yet.

| Source | How | Page |
|---|---|---|
| Apple Health | File import (the export zip from the Health app) | [Apple Health](/ha-local-health/sources/apple-health/) |
| Google Health (Fitbit) | File import (a Google Takeout export) | [Google Takeout](/ha-local-health/sources/google-takeout/) |
| Withings | Home Assistant integration | [Withings](/ha-local-health/sources/withings/) |
| Google Health (Fitbit) | Home Assistant integration | [Google Health](/ha-local-health/sources/google-health/) |
| Any other integration | Home Assistant integration, two generic rules | [below](#any-other-integration) |

Braun devices are Local Health's own: see [Devices](/ha-local-health/devices/irt6575/).

:::caution[Want another source, or something a page lists as not kept?]
**[Open an issue](https://github.com/cedhuf/ha-local-health/issues/new) before sending code.**
For an integration, include its name, its sensors' unique ids (Settings > Entities, open a sensor, gear icon), their units, and what each one measures. Local Health only keeps a value once it knows exactly which measurement it is and in which unit: a guess would store wrong values, and they would stay in the history for good. Each addition is checked against real data first.
:::

## How integrations are read

Local Health recognises an integration's sensors by the end of their unique id, which each integration keeps stable, and converts their values to its own units. It offers to keep them; nothing is kept until you link them to a person.

- A value given per day or per night (a day's steps, a night's sleep) is stored once per day, dated at local midnight, so it lines up with the same value imported from Apple Health.
- Day counters (steps, active energy, distance, floors) also keep every value the sensor shows during the day, so the day can be read hour by hour.
- When a sensor is linked, what Home Assistant's recorder still holds (10 days by default) is read back.
- Identical consecutive values are not seen: Home Assistant records no state change for them.

## Any other integration

Two generic rules apply to every other integration:

- a sensor with the `weight` device class, in kg or lb (goals excluded), is kept as **Weight**;
- a sensor in `bpm` is kept as **Heart rate**.

Anything else is not offered, for the reason given above: a guess would store wrong values.
