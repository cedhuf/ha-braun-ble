# Google Health (Google Takeout)

Read from a Google Takeout export of your Google Health (Fitbit) data, imported from the panel. Every row names its data source: a tracker (such as Fitbit Air), the Google Health app computing from the trackers, or an app that Apple Health passed on (`<name> Health Kit`). Each one becomes its own source, ranked by **Order of sources** like any other. Importing the same file again adds nothing twice.

## Kept

| Folder | Kept as |
|---|---|
| Heart Rate | Heart rate, every sample |
| Oxygen Saturation | SpO₂, every sample |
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

The import page lists what an export holds that Local Health left out, with counts. Measured on a real export (2026-12-14, a Google account since 2015, a Fitbit Air since June 2026):

| File or folder | Rows | What it is |
|---|---|---|
| Calories In Heart Rate Zone | 6,258,726 | Calories per minute and heart rate zone, the same minutes as Calories |
| UserActivityProbabilities | 1,565,605 | The tracker's activity classifier, per second |
| UserSensorCompressionToken | 1,565,605 | Compressed raw sensor data, per second |
| Micro Motion | 488,457 | Wrist movement every 30 s, used for sleep |
| Micro Stillness | 322,141 | Still or not, used for sleep |
| Live Pace | 298,766 | Steps, distance and climb per second during activity |
| Activity Level | 259,359 | Sedentary to very active, per minute |
| Time In Heart Rate Zone | 259,296 | The heart rate zone of each minute |
| Daily Heart Rate Zones | 8,678 | The zone limits of each day |
| TakeoutIrnAfibAlertWindows | 2,878 | Irregular rhythm (AFib) checks, per window |
| Sedentary Period | 2,414 | Periods without moving |
| Swim Lengths Data | 2,087 | Pool lengths: time, strokes, style |
| Respiratory Rate Sleep Summary | 360 | Breathing rate per sleep stage |
| GoalSettingsHistory | 318 | Goals |
| AppContentHistory | 297 | Cards the app showed |
| Cardio Load Observed Interval, Cardio Acute Chronic Workload Ratio | 373 | Training load range and ratio |
| Daily Oxygen Saturation, Daily Heart Rate Variability | 361 | Nightly summaries; the detail is kept |
| UserExercises | 90 | Exercises: type, duration, energy, distance |
| UserConversations | 80 | Coach conversations: never read |
| general_HealthGuardianMonthlySummary, general_BloodPressureAssessment, general_DailyInsulinResistance | 12 | Monthly assessments, classifications only |
| Device events (charger, battery, temperature, power) | 4 files | The tracker's own state |
| Settings, profile, devices, subscriptions, social, surveys | 1 to 11 each | Account data, not health data |

Activity probabilities and sensor compression tokens (raw output of the tracker's classifiers), calories per heart rate zone, micro motion and micro stillness, live pace, time in heart rate zone, daily heart rate zones, activity level, sedentary periods, swim lengths, respiratory rate per sleep stage, acute to chronic workload ratio, cardio load observed interval, the daily HRV and SpO₂ summaries (the detail is kept), monthly assessments, exercises, AFib alert windows, device events, settings, profile, social and surveys. The coach conversations are never read. The import page lists what it left out, with counts.
