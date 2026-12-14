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

Activity probabilities and sensor compression tokens (raw output of the tracker's classifiers), calories per heart rate zone, micro motion and micro stillness, live pace, time in heart rate zone, daily heart rate zones, activity level, sedentary periods, swim lengths, respiratory rate per sleep stage, acute to chronic workload ratio, cardio load observed interval, the daily HRV and SpO₂ summaries (the detail is kept), monthly assessments, exercises, AFib alert windows, device events, settings, profile, social and surveys. The coach conversations are never read. The import page lists what it left out, with counts.
