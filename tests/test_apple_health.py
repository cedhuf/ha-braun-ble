# ruff: noqa: E501  (the fixture keeps real export lines whole)
import zipfile

from local_health.importers.apple_health import parse

XML = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE HealthData [
<!ELEMENT HealthData (Record*)>
<!ATTLIST HealthData locale CDATA #REQUIRED>
]>
<HealthData locale="fr_FR">
 <Record type="HKQuantityTypeIdentifierHeartRate" sourceName="Watch" unit="count/min" startDate="2025-09-29 06:35:18 +0100" endDate="2025-09-29 06:35:18 +0100" value="56"/>
 <Record type="HKQuantityTypeIdentifierBodyMass" sourceName="Scale" unit="lb" startDate="2025-09-30 13:33:06 +0100" endDate="2025-09-30 13:33:06 +0100" value="132"/>
 <Record type="HKQuantityTypeIdentifierOxygenSaturation" sourceName="Watch" unit="%" startDate="2023-03-10 07:46:00 +0100" endDate="2023-03-10 07:46:00 +0100" value="0.98"/>
 <Record type="HKQuantityTypeIdentifierStepCount" sourceName="iPhone" unit="count" startDate="2025-10-15 13:30:59 +0100" endDate="2025-10-15 13:39:08 +0100" value="600"/>
 <Record type="HKQuantityTypeIdentifierStepCount" sourceName="Watch" unit="count" startDate="2025-10-15 13:30:59 +0100" endDate="2025-10-15 13:39:08 +0100" value="650"/>
 <Record type="HKQuantityTypeIdentifierStepCount" sourceName="Watch" unit="count" startDate="2025-10-15 18:00:00 +0100" endDate="2025-10-15 18:10:00 +0100" value="100"/>
 <Record type="HKCategoryTypeIdentifierSleepAnalysis" sourceName="Watch" startDate="2025-10-15 22:00:00 +0100" endDate="2025-10-15 23:00:00 +0100" value="HKCategoryValueSleepAnalysisAsleepCore"/>
 <Record type="HKCategoryTypeIdentifierSleepAnalysis" sourceName="Watch" startDate="2025-10-15 23:00:00 +0100" endDate="2025-10-16 02:00:00 +0100" value="HKCategoryValueSleepAnalysisAsleepCore"/>
 <Record type="HKCategoryTypeIdentifierSleepAnalysis" sourceName="Watch" startDate="2025-10-16 02:00:00 +0100" endDate="2025-10-16 02:30:00 +0100" value="HKCategoryValueSleepAnalysisAwake"/>
 <Record type="HKCategoryTypeIdentifierSleepAnalysis" sourceName="Watch" startDate="2025-10-16 02:30:00 +0100" endDate="2025-10-16 06:30:00 +0100" value="HKCategoryValueSleepAnalysisAsleepDeep"/>
 <Correlation type="HKCorrelationTypeIdentifierBloodPressure" startDate="2023-08-27 20:11:00 +0100" endDate="2023-08-27 20:11:00 +0100">
  <Record type="HKQuantityTypeIdentifierBloodPressureSystolic" sourceName="Cuff" unit="mmHg" startDate="2023-08-27 20:11:00 +0100" endDate="2023-08-27 20:11:00 +0100" value="999"/>
 </Correlation>
 <Record type="HKQuantityTypeIdentifierBloodPressureSystolic" sourceName="Cuff" unit="mmHg" startDate="2023-08-27 20:11:00 +0100" endDate="2023-08-27 20:11:00 +0100" value="154"/>
</HealthData>
"""


def test_parse_apple_health(tmp_path):
    path = tmp_path / "export.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("apple_health_export/export.xml", XML)
        archive.writestr("apple_health_export/export_cda.xml", "<ClinicalDocument/>")
    batches, progress = [], []
    result = parse(str(path), "person1234", batches.append, progress.append)
    measurements = [m for b in batches for m in b.measurements]
    by_metric = {m.metric: m.value for m in measurements}
    assert round(by_metric["weight"], 2) == 59.87
    assert by_metric["spo2"] == 98
    # The copy inside the correlation is skipped.
    assert [m.value for m in measurements if m.metric == "blood_pressure_systolic"] == [154]
    assert [v for b in batches for _, v in b.heart_rate] == [56]
    from local_health.importers.apple_health import daily

    rows = {(m.metric, m.measured_at.date().isoformat()): m.value for m in daily("person1234", result)}
    assert rows[("steps", "2025-10-15")] == 750
    # The hour before midnight counts for the night that ends on the 16th.
    assert rows[("sleep_session", "2025-10-16")] == 480
    assert ("sleep_session", "2025-10-15") not in rows
    assert progress[-1] == 1.0

    from local_health.importers.apple_health import nights

    app, segments = nights(result)["2025-10-16"]
    assert app == "Watch"
    assert [stage for *_, stage in segments] == ["core", "core", "awake", "deep"]
