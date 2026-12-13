# Apple Health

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

The import page lists what an export holds that Local Health left out, with counts. Measured on a real export (2026-12-13, about ten years of iPhone and Watch data):

| Apple type | Records | What it is |
|---|---|---|
| `BasalEnergyBurned` | 360,083 | Energy burned at rest, samples through the day |
| `WalkingStepLength` | 83,540 | Step length while walking |
| `WalkingSpeed` | 83,535 | Walking speed |
| `WalkingDoubleSupportPercentage` | 76,222 | Share of time with both feet on the ground |
| `AppleStandTime` | 73,776 | Time standing, samples through the day |
| `PhysicalEffort` | 65,327 | Effort, in METs |
| `AppleExerciseTime` | 60,608 | Exercise minutes, samples through the day |
| `WalkingAsymmetryPercentage` | 39,471 | Walking asymmetry |
| `EnvironmentalAudioExposure` | 38,131 | Ambient sound level |
| `AppleStandHour` | 24,011 | Hours with standing |
| `StairDescentSpeed`, `StairAscentSpeed` | 8,306 | Speed on stairs |
| `HandwashingEvent` | 2,667 | Handwashing, Watch event |
| `ActivitySummary` | 2,096 | Daily rings: move, exercise and stand, with goals |
| `HeadphoneAudioExposure` | 1,938 | Headphone sound level |
| `DistanceCycling` | 1,290 | Cycling distance |
| `SwimmingStrokeCount`, `DistanceSwimming` | 1,547 | Swimming strokes and distance |
| `AudioExposureEvent`, `HeadphoneAudioExposureEvent` | 581 | Loud environment or headphone alerts |
| `TimeInDaylight` | 357 | Time in daylight |
| `EnvironmentalSoundReduction` | 327 | Sound reduction by AirPods |
| `AppleWalkingSteadiness` | 272 | Walking steadiness |
| `Workout` | 233 | Workouts: type, duration, energy, distance |
| `SixMinuteWalkTestDistance` | 120 | Estimated six-minute walk distance |
| `DietaryWater` | 66 | Water drunk |
| `MindfulSession` | 15 | Mindfulness sessions |
| `RunningSpeed` | 11 | Running speed |
| `HeartRateRecoveryOneMinute` | 2 | Heart rate recovery after exercise |
| `NumberOfTimesFallen`, `HighHeartRateEvent`, `Fatigue`, `ECGOtherSymptom`, `EstimatedWorkoutEffortScore` | 1 each | Falls, alerts, symptoms, workout effort |
| `SleepDurationGoal` | 1 | A goal, not a measurement |
| `Audiogram`, `ClinicalRecord` | 1 each | Hearing test, health record |

Also not read:

- **Record metadata**: the device, and keys such as the heart rate's motion context. Only the app name is kept.
- **Files beside `export.xml`**: electrocardiograms (`electrocardiograms/*.csv`, one file per ECG), workout routes (`workout-routes/*.gpx`), clinical records (`clinical-records/`) and `export_cda.xml`.

Other exports can hold types missing from this list; the import page shows them.
