---
title: "Google Health (Google Takeout)"
sidebar:
  label: "Google Takeout"
---
Read from a Google Takeout export of your Google Health (Fitbit) data, imported from the panel. Every row names its data source: a tracker (such as Fitbit Air), the Google Health app computing from the trackers, or an app that Apple Health passed on (`<name> Health Kit`). Each one becomes its own source, ranked by **Order of sources** like any other. Importing the same file again adds nothing twice.

## Kept

| Folder | Kept as |
|---|---|
| Heart Rate | Heart rate, every sample |
| Oxygen Saturation | SpO₂, every sample except those at exactly 50 %: Fitbit writes 50 for a minute it could not measure (always exactly 50, often at the start and end of a night), and its own averages leave them out. The import result counts them as "Oxygen Saturation, not measured". |
| Body Temperature | Skin temperature, every sample |
| Heart Rate Variability | HRV (RMSSD), every 5-minute value |
| Steps, Distance, Floors, Active Energy Burned | Every minute, and the day totals counted from them |
| Weight, Height | Weight, height |
| Core Body Temperature | Body temperature |
| Respiratory Rate, Daily Respiratory Rate | Respiratory rate |
| Daily Sleep Temperature Derivations | Wrist temperature during sleep (the nightly value) |
| Daily Resting Heart Rate | Resting heart rate |
| Daily Readiness | Readiness (the score) |
| Cardio Load | Cardio load, summed per day |
| Active Minutes | Light, moderate and vigorous activity, per day |
| Active Zone Minutes | Fat burn, cardio and peak zone minutes, and their total, per day |
| Calories | Total energy per day, on days a tracker measured |
| UserSleeps, UserSleepStages, UserSleepScores | Sleep per night, its stages (light, deep, REM, awake) and its score |

- The Calories folder fills every minute since the account was created with an estimated basal rate. A day whose minutes are all the same value was estimated, not measured, and is left out.
- Sleep computed twice (two versions of Google's algorithm) keeps the newest.
- With a single tracker paired, what the Google Health app computes (HRV, resting heart rate, sleep...) counts as that tracker's.
- SpO₂, temperature and respiratory rate passed on by Apple Health are readings: one equal to a reading already stored from another source is a copy and is not stored twice.

## Not kept yet

What Local Health does not keep yet, as seen in exports so far. The import page lists what a given export left out, with counts: if a type matters to you, or one is missing from this list, [open an issue](https://github.com/cedhuf/ha-local-health/issues/new) with its name.

| File or folder | What it is |
| --- | --- |
| Calories In Heart Rate Zone | Calories per minute and heart rate zone, the same minutes as Calories |
| UserActivityProbabilities | The tracker's activity classifier, per second |
| UserSensorCompressionToken | Compressed raw sensor data, per second |
| Micro Motion | Wrist movement every 30 s, used for sleep |
| Micro Stillness | Still or not, used for sleep |
| Live Pace | Steps, distance and climb per second during activity |
| Activity Level | Sedentary to very active, per minute |
| Time In Heart Rate Zone | The heart rate zone of each minute |
| Daily Heart Rate Zones | The zone limits of each day |
| TakeoutIrnAfibAlertWindows | Irregular rhythm (AFib) checks, per window |
| Sedentary Period | Periods without moving |
| Swim Lengths Data | Pool lengths: time, strokes, style |
| Respiratory Rate Sleep Summary | Breathing rate per sleep stage |
| GoalSettingsHistory | Goals |
| AppContentHistory | Cards the app showed |
| Cardio Load Observed Interval, Cardio Acute Chronic Workload Ratio | Training load range and ratio |
| Daily Oxygen Saturation, Daily Heart Rate Variability | Nightly summaries; the detail is kept |
| UserExercises | Exercises: type, duration, energy, distance |
| UserConversations | Coach conversations: never read |
| general_HealthGuardianMonthlySummary, general_BloodPressureAssessment, general_DailyInsulinResistance | Monthly assessments, classifications only |
| Device events (charger, battery, temperature, power) | The tracker's own state |
| Settings, profile, devices, subscriptions, social, surveys | Account data, not health data |
