---
title: "Apple Health"
---
Read from the export zip of the Health app (profile picture, **Export All Health Data**), imported from the panel. Importing the same file again adds nothing twice.

## Kept

| Apple type | Kept as |
|---|---|
| `HeartRate` | Heart rate, every sample, one series per app |
| `StepCount` | Steps, every sample per app, and a daily total |
| `ActiveEnergyBurned` | Active energy, every sample per app, and a daily total |
| `DistanceWalkingRunning` | Walking and running distance, every sample per app, and a daily total |
| `FlightsClimbed` | Floors climbed, every sample per app, and a daily total |
| `SleepAnalysis` | Sleep per night, and every app's stages (core, deep, REM, awake, in bed) |
| `RestingHeartRate` | Resting heart rate |
| `WalkingHeartRateAverage` | Walking heart rate |
| `HeartRateVariabilitySDNN` | Heart rate variability (SDNN) |
| `OxygenSaturation` | SpO₂ |
| `RespiratoryRate` | Respiratory rate |
| `BodyMass` | Weight |
| `BodyFatPercentage` | Body fat |
| `LeanBodyMass` | Lean body mass |
| `BodyMassIndex` | BMI |
| `Height` | Height |
| `VO2Max` | VO₂ max |
| `BloodPressureSystolic`, `BloodPressureDiastolic` | Blood pressure |
| `BodyTemperature` | Body temperature |
| `AppleSleepingWristTemperature` | Wrist temperature during sleep |
| `AppleSleepingBreathingDisturbances` | Breathing disturbances during sleep |

Each reading keeps the app it came from. The daily total keeps the app with the largest total, since iPhone and Watch count the same steps; the other apps stay in their samples.

## Not kept yet

What Local Health does not keep yet, as seen in exports so far. The import page lists what a given export left out, with counts: if a type matters to you, or one is missing from this list, [open an issue](https://github.com/cedhuf/ha-local-health/issues/new) with its name.

| Apple type | What it is |
| --- | --- |
| `BasalEnergyBurned` | Energy burned at rest, samples through the day |
| `WalkingStepLength` | Step length while walking |
| `WalkingSpeed` | Walking speed |
| `WalkingDoubleSupportPercentage` | Share of time with both feet on the ground |
| `AppleStandTime` | Time standing, samples through the day |
| `PhysicalEffort` | Effort, in METs |
| `AppleExerciseTime` | Exercise minutes, samples through the day |
| `WalkingAsymmetryPercentage` | Walking asymmetry |
| `EnvironmentalAudioExposure` | Ambient sound level |
| `AppleStandHour` | Hours with standing |
| `StairDescentSpeed`, `StairAscentSpeed` | Speed on stairs |
| `HandwashingEvent` | Handwashing, Watch event |
| `ActivitySummary` | Daily rings: move, exercise and stand, with goals |
| `HeadphoneAudioExposure` | Headphone sound level |
| `DistanceCycling` | Cycling distance |
| `SwimmingStrokeCount`, `DistanceSwimming` | Swimming strokes and distance |
| `AudioExposureEvent`, `HeadphoneAudioExposureEvent` | Loud environment or headphone alerts |
| `TimeInDaylight` | Time in daylight |
| `EnvironmentalSoundReduction` | Sound reduction by AirPods |
| `AppleWalkingSteadiness` | Walking steadiness |
| `Workout` | Workouts: type, duration, energy, distance |
| `SixMinuteWalkTestDistance` | Estimated six-minute walk distance |
| `DietaryWater` | Water drunk |
| `MindfulSession` | Mindfulness sessions |
| `RunningSpeed` | Running speed |
| `HeartRateRecoveryOneMinute` | Heart rate recovery after exercise |
| `NumberOfTimesFallen`, `HighHeartRateEvent`, `Fatigue`, `ECGOtherSymptom`, `EstimatedWorkoutEffortScore` | Falls, alerts, symptoms, workout effort |
| `SleepDurationGoal` | A goal, not a measurement |
| `Audiogram`, `ClinicalRecord` | Hearing test, health record |

Also not read:

- **Record metadata**: keys such as the heart rate's motion context. The app and the device model are kept.
- **Files beside `export.xml`**: electrocardiograms (`electrocardiograms/*.csv`, one file per ECG), workout routes (`workout-routes/*.gpx`), clinical records (`clinical-records/`) and `export_cda.xml`.
