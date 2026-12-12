# Recognised health integrations

> [!IMPORTANT]
> **Want another integration recognised? [Open an issue](https://github.com/cedhuf/ha-braun-ble/issues/new) before sending code.**
> Include the integration's name, its sensors' unique ids (Settings > Entities, open a sensor, gear icon), their units, and what each one measures. Local Health only keeps an entity once it knows exactly which measurement it is and in which unit: a guess would store wrong values for good, and the history it keeps is the whole point. Each addition is checked against real sensors first.

Local Health offers to keep the sensors listed below. A value given per day or per night is stored once per day, dated at midnight, so it lines up with the same value imported from Apple Health. It recognises them by the end of their unique id, which each integration keeps stable, and converts their values to its own units.

## Withings

| Sensor (unique id ends with) | Kept as |
|---|---|
| `weight_kg` | Weight |
| `fat_ratio_pct` | Body fat |
| `fat_mass_kg` | Fat mass |
| `fat_free_mass_kg` | Lean body mass |
| `muscle_mass_kg` | Muscle mass |
| `bone_mass_kg` | Bone mass |
| `heart_pulse_bpm` | Pulse |
| `pulse_wave_velocity` | Pulse wave velocity |
| `activity_steps_today` | Steps, per day |
| `activity_active_calories_burnt_today` | Active energy, per day |
| `activity_distance_today` | Distance, per day |
| `sleep_total_sleep_time_seconds` | Sleep, per night |
| `sleep_deep_duration_seconds`, `sleep_light_duration_seconds`, `sleep_rem_duration_seconds` | Deep, light and REM sleep, per night |
| `sleep_awake_during_sleep_seconds` | Awake in the night, per night |
| `sleep_score` | Sleep score, per night |
| `sleep_apnea_hypopnea_index` | Apnea-hypopnea index, per night |
| `sleep_respiratory_average_bpm` | Respiratory rate, per night |

## Google Health

| Sensor (unique id ends with) | Kept as |
|---|---|
| `weight` | Weight |
| `body_fat` | Body fat |
| `body_mass_index` | BMI |
| `height` | Height |
| `steps` | Steps, per day |
| `active_calories` | Active energy, per day |
| `distance` | Distance, per day |
| `floors` | Floors climbed, per day |
| `resting_heart_rate` | Resting heart rate, per day |
| `heart_rate_variability` | Heart rate variability (RMSSD), per day |
| `oxygen_saturation` | SpO₂, per day |
| `respiratory_rate` | Respiratory rate, per day |
| `sleep_asleep` | Sleep, per night |
| `sleep_deep`, `sleep_light`, `sleep_rem` | Deep, light and REM sleep, per night |
| `sleep_awake` | Awake in the night, per night |
| `vo2_max` | VO₂ max, per day |

## Any other integration

Two generic rules apply to every other integration:

- a sensor with the `weight` device class, in kg or lb (goals excluded), is kept as **Weight**;
- a sensor in `bpm` is kept as **Heart rate**.

Anything else is not offered. That is deliberate, see above.
