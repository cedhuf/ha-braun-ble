---
title: "Google Health (Fitbit)"
---
Read from Home Assistant's Google Health integration. Sensor names below are the end of each sensor's unique id. Inventory checked against a real installation on 2026-12-13.

## Kept

| Sensor | Kept as |
|---|---|
| `weight` | Weight |
| `body_fat` | Body fat |
| `body_mass_index` | BMI |
| `height` | Height |
| `steps` | Steps, per day and through the day |
| `active_calories` | Active energy, per day and through the day |
| `distance` | Distance, per day and through the day |
| `floors` | Floors climbed, per day and through the day |
| `resting_heart_rate` | Resting heart rate, per day |
| `heart_rate_variability` | Heart rate variability (RMSSD), per day |
| `oxygen_saturation` | SpO₂, per day |
| `respiratory_rate` | Respiratory rate, per day |
| `sleep_asleep` | Sleep, per day |
| `sleep_deep`, `sleep_light`, `sleep_rem` | Deep, light and REM sleep, per day |
| `sleep_awake` | Awake in the night, per day |
| `vo2_max` | VO₂ max, per day |
| `sleep_in_bed` | Time in bed, per day |
| `sleep_to_fall_asleep` | Time to fall asleep, per day |
| `sleep_after_wakeup` | In bed after waking, per day |
| `total_calories` | Total energy, per day |
| `elevation` | Elevation gained, per day |
| `light_activity`, `moderate_activity`, `vigorous_activity` | Light, moderate and vigorous activity, per day |
| `sedentary_time` | Sedentary time, per day |
| `active_zone_minutes`, `fat_burn_`, `cardio_`, `peak_active_zone_minutes` | Active zone minutes, in all and by zone, per day |
| `hydration` | Water drunk, per day |
| `calories_consumed`, `calories_from_fat` | Energy eaten and energy from fat, per day |
| `total_fat`, `total_carbohydrate`, `protein`, `dietary_fiber`, `sugar`, `sodium` | Nutrition, per day |

The sensors show the last sleep session, naps included. A session counts for the day it ends, dated by `sleep_end_time`, and a day adds up all its sessions, as Fitbit does. `sleep_start_time` tells the sessions apart: a night synced while still asleep, then again in the morning, or shown again after a restart, counts once.

The integration gives no sleep timeline, only each session's totals: the night card shows them as a split, not as a hypnogram. Heart rate itself (the continuous series) is not exposed by the integration.

## Not kept yet

| Sensor | What it is |
|---|---|
| `sleep_start_time`, `sleep_end_time` | When a session started and ended: used to date and tell sessions apart, not stored as values of their own |

Left out on purpose: the tracker's battery level and last sync time.
