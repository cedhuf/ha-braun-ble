---
title: "Sending temperatures to Apple Health"
sidebar:
  label: "Temperatures to Apple Health"
---
Local Health can log each ThermoScan reading into **Apple Health** (HealthKit) through the iOS **Shortcuts** app.

The Home Assistant Companion App can read from Apple Health, but iOS does not let a third-party app write to HealthKit in the background without asking. Shortcuts can, so it does the writing.

## With a notification

Each new reading sends a notification to your iPhone. Tapping it runs the shortcut, which logs the temperature in Apple Health.

### 1. Create the shortcut

1. Open the **Shortcuts** app on your iPhone.
2. Tap **+** and name the new shortcut **`Log Temperature`**.
3. Add the action **"Get Shortcut Input"**.
4. Add the action **"Log Health Sample"**:
   - Type: **Body Temperature**
   - Value: *Shortcut Input* (as *Number*)
   - Unit: **°C** (or **°F**)
   - Date: **Current Date**
5. Save the shortcut.

### 2. Add the automation in Home Assistant

```yaml
alias: "Local Health - Log temperature to Apple Health"
description: "Send push notification to iPhone with a direct shortcut link"
trigger:
  - platform: event
    event_type: local_health_measurement
condition:
  # The event also fires for blood pressure readings.
  - condition: template
    value_template: "{{ trigger.event.data.temperature is defined }}"
action:
  - service: notify.notify
    data:
      title: "🌡️ Braun ThermoScan: {{ trigger.event.data.temperature }}°C"
      message: "Tap to record in Apple Health"
      data:
        url: "shortcuts://run-shortcut?name=Log%20Temperature&input={{ trigger.event.data.temperature }}"
```

## Without tapping

An iOS personal automation can log the reading on its own:

1. In the **Shortcuts** app, open the **Automation** tab.
2. Create a personal automation:
   - Trigger: for example a Home Assistant notification or a webhook.
   - Turn off **"Ask Before Running"**.
3. In its actions:
   - Use the Home Assistant action **"Get state of entity"** on `sensor.braun_thermoscan_7_connect_temperature`.
   - Add **"Log Health Sample"** with that temperature.
