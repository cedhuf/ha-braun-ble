"""Measurement kinds: what a device measures and how it is shown, independent of its protocol."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfMass, UnitOfPressure, UnitOfTemperature
from homeassistant.util.unit_conversion import MassConverter, PressureConverter, TemperatureConverter


@dataclass(frozen=True, kw_only=True)
class DeviceSensorDescription(SensorEntityDescription):
    """Sensor reading one field of the latest record."""

    # Also show the latest record's time and details as attributes.
    record_attributes: bool = False


@dataclass(frozen=True)
class Statistic:
    """Long-term statistic written at the real measurement time for each person."""

    field: str
    unit: str
    unit_class: str | None
    name_suffix: str = ""


@dataclass(frozen=True)
class MeasurementKind:
    """Fields, entities and texts for one kind of measurement."""

    key: str
    # Fields a record must carry to count as a measurement.
    value_fields: tuple[str, ...]
    # Store metric of each value field.
    metrics: dict[str, str]
    # Extra record fields shown as attributes.
    attributes: tuple[str, ...]
    device_sensors: tuple[DeviceSensorDescription, ...]
    person_sensors: tuple[SensorEntityDescription, ...]
    statistics: tuple[Statistic, ...]
    # Short text for a record, such as "36,7 °C", in the given language and temperature unit.
    format_value: Callable[[dict[str, Any], str, str], str]
    # Optional context added to notifications, such as the age profile.
    format_details: Callable[[dict[str, Any], str], str] = lambda _record, _language: ""

    def is_measurement(self, record: dict[str, Any]) -> bool:
        """Return whether a record carries every value field."""
        return all(field in record for field in self.value_fields)


# What the thermometer screen showed for a failed reading.
READING_ERROR_SCREENS = {"low": "LO", "high": "HI"}


def _format_temperature(record: dict[str, Any], language: str, unit: str) -> str:
    if error := record.get("error"):
        return READING_ERROR_SCREENS.get(error, "ERROR")
    value = record.get("temperature")
    if unit == UnitOfTemperature.CELSIUS or value is None:
        text = f"{value} {UnitOfTemperature.CELSIUS}"
    else:
        converted = TemperatureConverter.convert(value, UnitOfTemperature.CELSIUS, unit)
        text = f"{converted:.1f} {unit}"
    return text.replace(".", ",") if language == "fr" else text


AGE_PROFILE_LABELS = {
    "en": {"0_3_months": "0-3 months", "3_36_months": "3-36 months", "over_36_months": "over 36 months"},
    "fr": {"0_3_months": "0-3 mois", "3_36_months": "3-36 mois", "over_36_months": "plus de 36 mois"},
}


def _format_age_profile(record: dict[str, Any], language: str) -> str:
    label = AGE_PROFILE_LABELS[language].get(record.get("age_profile") or "")
    if not label:
        return ""
    return f" (profil {label})" if language == "fr" else f" ({label} profile)"


TEMPERATURE = MeasurementKind(
    key="temperature",
    value_fields=("temperature",),
    metrics={"temperature": "body_temperature"},
    attributes=("ambient_temperature", "age_profile"),
    device_sensors=(
        DeviceSensorDescription(
            key="temperature",
            translation_key="temperature",
            device_class=SensorDeviceClass.TEMPERATURE,
            state_class=SensorStateClass.MEASUREMENT,
            native_unit_of_measurement=UnitOfTemperature.CELSIUS,
            icon="mdi:thermometer",
            record_attributes=True,
        ),
        DeviceSensorDescription(
            key="age_profile",
            translation_key="age_profile",
            device_class=SensorDeviceClass.ENUM,
            options=["0_3_months", "3_36_months", "over_36_months"],
            icon="mdi:human-child",
        ),
        DeviceSensorDescription(
            key="ambient_temperature",
            translation_key="ambient_temperature",
            device_class=SensorDeviceClass.TEMPERATURE,
            state_class=SensorStateClass.MEASUREMENT,
            native_unit_of_measurement=UnitOfTemperature.CELSIUS,
            entity_registry_enabled_default=False,
        ),
    ),
    person_sensors=(
        SensorEntityDescription(
            key="temperature",
            translation_key="person_temperature",
            device_class=SensorDeviceClass.TEMPERATURE,
            native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        ),
    ),
    statistics=(Statistic("temperature", UnitOfTemperature.CELSIUS, TemperatureConverter.UNIT_CLASS),),
    format_value=_format_temperature,
    format_details=_format_age_profile,
)

BPM = "bpm"
BLOOD_PRESSURE_FLAGS = {
    "en": {
        "body_movement": "body movement",
        "cuff_too_loose": "cuff too loose",
        "irregular_pulse": "irregular pulse",
    },
    "fr": {
        "body_movement": "mouvement détecté",
        "cuff_too_loose": "brassard trop lâche",
        "irregular_pulse": "pouls irrégulier",
    },
}


def _format_blood_pressure(record: dict[str, Any], language: str, _unit: str) -> str:
    pulse = "pouls" if language == "fr" else "pulse"
    return f"{record.get('systolic')}/{record.get('diastolic')} mmHg, {pulse} {record.get('pulse')}"


def _format_blood_pressure_details(record: dict[str, Any], language: str) -> str:
    parts = []
    if user := record.get("user"):
        parts.append(f"utilisateur {user}" if language == "fr" else f"user {user}")
    parts += [label for flag, label in BLOOD_PRESSURE_FLAGS[language].items() if record.get(flag)]
    return f" ({', '.join(parts)})" if parts else ""


def _pressure_sensor(key: str, record_attributes: bool = False, **kwargs: Any) -> DeviceSensorDescription:
    return DeviceSensorDescription(
        key=key,
        translation_key=key,
        device_class=SensorDeviceClass.PRESSURE,
        native_unit_of_measurement=UnitOfPressure.MMHG,
        suggested_display_precision=0,
        icon="mdi:heart-pulse",
        record_attributes=record_attributes,
        **kwargs,
    )


def _pulse_sensor(**kwargs: Any) -> DeviceSensorDescription:
    return DeviceSensorDescription(
        key="pulse",
        translation_key="pulse",
        native_unit_of_measurement=BPM,
        suggested_display_precision=0,
        icon="mdi:heart",
        **kwargs,
    )


BLOOD_PRESSURE = MeasurementKind(
    key="blood_pressure",
    value_fields=("systolic", "diastolic", "pulse"),
    metrics={
        "systolic": "blood_pressure_systolic",
        "diastolic": "blood_pressure_diastolic",
        "pulse": "pulse",
    },
    attributes=("mean_arterial_pressure", "user", "body_movement", "cuff_too_loose", "irregular_pulse"),
    device_sensors=(
        _pressure_sensor("systolic", record_attributes=True, state_class=SensorStateClass.MEASUREMENT),
        _pressure_sensor("diastolic", state_class=SensorStateClass.MEASUREMENT),
        _pulse_sensor(state_class=SensorStateClass.MEASUREMENT),
    ),
    # No state class on people: their statistics are written at the measurement time instead.
    person_sensors=(_pressure_sensor("systolic"), _pressure_sensor("diastolic"), _pulse_sensor()),
    statistics=(
        Statistic("systolic", UnitOfPressure.MMHG, PressureConverter.UNIT_CLASS, " systolic"),
        Statistic("diastolic", UnitOfPressure.MMHG, PressureConverter.UNIT_CLASS, " diastolic"),
        Statistic("pulse", BPM, None, " pulse"),
    ),
    format_value=_format_blood_pressure,
    format_details=_format_blood_pressure_details,
)


def _format_body(record: dict[str, Any], language: str, _unit: str) -> str:
    text = f"{record.get('weight')} kg"
    if heart_rate := record.get("heart_rate"):
        text += f", {heart_rate} {BPM}"
    return text.replace(".", ",") if language == "fr" else text


def _weight_sensor(**kwargs: Any) -> DeviceSensorDescription:
    return DeviceSensorDescription(
        key="weight",
        translation_key="weight",
        device_class=SensorDeviceClass.WEIGHT,
        native_unit_of_measurement=UnitOfMass.KILOGRAMS,
        suggested_display_precision=2,
        **kwargs,
    )


def _heart_rate_sensor(**kwargs: Any) -> DeviceSensorDescription:
    return DeviceSensorDescription(
        key="heart_rate",
        translation_key="heart_rate",
        native_unit_of_measurement=BPM,
        suggested_display_precision=0,
        icon="mdi:heart",
        **kwargs,
    )


BODY = MeasurementKind(
    key="body",
    value_fields=("weight",),
    metrics={"weight": "weight", "heart_rate": "heart_rate", "bmi": "bmi"},
    attributes=("impedance", "user"),
    device_sensors=(
        _weight_sensor(record_attributes=True, state_class=SensorStateClass.MEASUREMENT),
        _heart_rate_sensor(state_class=SensorStateClass.MEASUREMENT),
        DeviceSensorDescription(
            key="impedance",
            translation_key="impedance",
            native_unit_of_measurement="Ω",
            state_class=SensorStateClass.MEASUREMENT,
            entity_registry_enabled_default=False,
        ),
    ),
    person_sensors=(
        _weight_sensor(),
        _heart_rate_sensor(),
        SensorEntityDescription(
            key="bmi",
            translation_key="bmi",
            native_unit_of_measurement="kg/m²",
            suggested_display_precision=1,
        ),
    ),
    statistics=(
        Statistic("weight", UnitOfMass.KILOGRAMS, MassConverter.UNIT_CLASS),
        Statistic("heart_rate", BPM, None, " heart rate"),
        Statistic("bmi", "kg/m²", None, " BMI"),
    ),
    format_value=_format_body,
)

KINDS = {kind.key: kind for kind in (TEMPERATURE, BLOOD_PRESSURE, BODY)}

# Device sensors every model has, whatever it measures.
BATTERY = SensorEntityDescription(
    key="battery",
    translation_key="battery",
    device_class=SensorDeviceClass.BATTERY,
    state_class=SensorStateClass.MEASUREMENT,
    native_unit_of_measurement=PERCENTAGE,
)
MODEL_NUMBER = SensorEntityDescription(
    key="model_number",
    translation_key="model_number",
    entity_category=EntityCategory.DIAGNOSTIC,
)
FIRMWARE = SensorEntityDescription(
    key="firmware",
    translation_key="firmware",
    entity_category=EntityCategory.DIAGNOSTIC,
)
COMMON_SENSORS = (BATTERY, MODEL_NUMBER, FIRMWARE)
