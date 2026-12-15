---
title: "Trends"
---
A person's page shows under **Trends** the charts of the metrics that have just changed, and an
arrow on their tiles wherever they appear. One rule covers every metric: there is no setting per
metric and no threshold to tune.

## The rule

A metric is rising when its **last 3 measurements are all above every one of the 7 before
them**, and falling when they are all below. Otherwise it has no trend.

What counts as a measurement:

- A spot reading (weight, blood pressure, temperature) is one measurement, however far apart the
  readings are: a weekly weigh-in and a daily one follow the same rule.
- A daily value (steps, sleep, resting heart rate) and a dense series (heart rate, SpO₂) give one
  measurement a day: the day's total or mean, from the source the order of sources counts.
  A day without samples takes the mean of that day's spot readings, so a sensor that follows an
  imported series carries the trend on. The current day is left out until it is over, since its
  totals are still growing.

A metric needs 10 measurements to be judged, and is left out when its last one is more than
30 days old.

## Why this rule

- **No noise from one odd value.** One bad night or one heavy day among the last three cannot
  make a trend: all three must agree.
- **Rare by chance.** For a metric that does not really change, three values above (or below) all
  seven before happen about once in 60. On ten months of one person's data, it flagged about one
  metric a day on average, none on a third of the days.
- **The same for everything.** It compares a metric with itself, so it needs no unit, no
  normal range and no per-metric threshold.

## What it is not

A trend says that something changed, not whether the change is good or bad, and it is not a
medical assessment. A rising weight may be what you wanted; a falling heart rate may be fitness.
The arrows carry no colour for that reason.

The constants live in `custom_components/local_health/core/trends.py`.
