---
title: "Withings"
---
Read from Home Assistant's [Withings integration](https://www.home-assistant.io/integrations/withings/). Sensor names below are the end of each sensor's unique id. Inventory checked against a real installation on 2026-12-13.

## Kept

| Sensor | Kept as |
|---|---|
| `weight_kg` | Weight |
| `fat_ratio_pct` | Body fat |
| `fat_mass_kg` | Fat mass |
| `fat_free_mass_kg` | Lean body mass |
| `muscle_mass_kg` | Muscle mass |
| `bone_mass_kg` | Bone mass |
| `heart_pulse_bpm` | Pulse |
| `pulse_wave_velocity` | Pulse wave velocity |
| `activity_steps_today` | Steps, per day and through the day |
| `activity_active_calories_burnt_today` | Active energy, per day and through the day |
| `activity_distance_today` | Distance, per day and through the day |
| `sleep_total_sleep_time_seconds` | Sleep, per night |
| `sleep_deep_duration_seconds`, `sleep_light_duration_seconds`, `sleep_rem_duration_seconds` | Deep, light and REM sleep, per night |
| `sleep_awake_during_sleep_seconds` | Awake in the night, per night |
| `sleep_score` | Sleep score, per night |
| `sleep_apnea_hypopnea_index` | Apnea-hypopnea index, per night |
| `sleep_respiratory_average_bpm` | Respiratory rate, per night |
| `systolic_blood_pressure_mmhg`, `diastolic_blood_pressure_mmhg` | Blood pressure |
| `spo2_pct` | SpO₂ |
| `body_temperature_c`, `temperature_c` | Body temperature |
| `skin_temperature_c` | Skin temperature |
| `height_m` | Height |
| `vo2_max` | VO₂ max |
| `hydration` | Body water (kg) |
| `extracellular_water`, `intracellular_water` | Extracellular and intracellular water |
| `visceral_fat` | Visceral fat |
| `vascular_age`, `metabolic_age` | Vascular age, metabolic age |
| `basal_metabolic_rate` | Basal metabolic rate |
| `electrodermal_activity_feet`, `_left_foot`, `_right_foot` | Electrodermal activity |
| `sleep_total_time_in_bed_seconds` | Time in bed, per night |
| `sleep_tosleep_duration_seconds` | Time to fall asleep, per night |
| `sleep_towakeup_duration_seconds` | In bed after waking, per night |
| `sleep_efficiency` | Sleep efficiency, per night |
| `sleep_wakeup_count`, `sleep_out_of_bed_count`, `sleep_rem_phase_count` | Times woken, times out of bed, REM phases, per night |
| `sleep_heart_rate_average_bpm`, `_min_bpm`, `_max_bpm` | Heart rate at night, per night |
| `sleep_hrv_start_ms`, `sleep_hrv_end_ms` | HRV at sleep onset and at waking, per night |
| `sleep_respiratory_min_bpm`, `sleep_respiratory_max_bpm` | Respiratory rate range, per night |
| `sleep_breathing_disturbances_intensity` | Breathing disturbance intensity (Withings' scale), per night |
| `sleep_snoring`, `sleep_snoring_eposode_count` | Snoring and snoring episodes, per night |
| `activity_total_calories_burnt_today` | Total energy, per day |
| `activity_floors_climbed_today` | Elevation gained, per day (Withings reports metres, not floors) |
| `activity_soft_duration_today`, `_moderate_`, `_intense_`, `_active_` | Light, moderate, vigorous and total active time, per day |

The integration gives no sleep timeline, only the night's totals: the night card shows them as a split, not as a hypnogram.

## Not kept yet

| Sensor | What it is |
|---|---|
| `workout_*` (type, duration, pause, intensity, energy, distance, elevation) and the `workouts` calendar | The last workout only: each new one replaces the previous |

Left out on purpose: `step_goal`, `sleep_goal` and `weight_goal` (goals, not measurements), `sleep_wakeup_duration_seconds` (Withings `wakeupduration`, all the time awake in bed; probably the time to fall asleep, the time awake during sleep and the time to get up added together, which are kept one by one), and device batteries.
