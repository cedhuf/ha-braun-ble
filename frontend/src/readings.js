// Rows of the board, in reading order. Blood pressure joins its two metrics in one cell.
export const ROWS = [
  { key: "temperature", metrics: ["body_temperature"], digits: 1, unit: "°C" },
  { key: "blood_pressure", metrics: ["blood_pressure_systolic", "blood_pressure_diastolic"], digits: 0, unit: "mmHg" },
  { key: "pulse", metrics: ["pulse"], digits: 0, unit: "bpm" },
  { key: "heart_rate", metrics: ["heart_rate"], digits: 0, unit: "bpm" },
  { key: "resting_heart_rate", metrics: ["resting_heart_rate"], digits: 0, unit: "bpm" },
  { key: "spo2", metrics: ["spo2"], digits: 0, unit: "%" },
  { key: "respiratory_rate", metrics: ["respiratory_rate"], digits: 0, unit: "/min" },
  { key: "hrv_rmssd", metrics: ["hrv_rmssd"], digits: 0, unit: "ms" },
  { key: "weight", metrics: ["weight"], digits: 1, unit: "kg" },
  { key: "body_fat", metrics: ["body_fat"], digits: 1, unit: "%" },
  { key: "steps", metrics: ["steps"], digits: 0, unit: "" },
  { key: "sleep_session", metrics: ["sleep_session"], digits: 0, unit: "min" },
];

/** The latest reading of one row for one person, or null. */
export function cell(latest, personId, row, lang) {
  const found = row.metrics.map((m) => latest.find((r) => r.person_id === personId && r.metric === m));
  if (!found[0]) return null;
  const format = new Intl.NumberFormat(lang, {
    minimumFractionDigits: row.digits,
    maximumFractionDigits: row.digits,
  });
  return {
    value: found.map((r) => (r ? format.format(r.value) : "–")).join("/"),
    unit: row.unit,
    at: new Date(found[0].measured_at),
  };
}

/** Compact age and how fresh it is: "fresh" under 6 h, "recent" under 3 days, else "stale". */
export function age(at, now, t) {
  const minutes = Math.max(0, Math.round((now - at) / 60000));
  const freshness = minutes < 360 ? "fresh" : minutes < 4320 ? "recent" : "stale";
  if (minutes < 1) return { text: t("now"), freshness };
  if (minutes < 60) return { text: t("min", { n: minutes }), freshness };
  if (minutes < 1440) return { text: t("hour", { n: Math.round(minutes / 60) }), freshness };
  return { text: t("day", { n: Math.round(minutes / 1440) }), freshness };
}

/** HA persons and Local Health's own persons as one household, the current user first. */
export function household(hass, persons) {
  const people = Object.values(hass.states)
    .filter((s) => s.entity_id.startsWith("person."))
    .map((s) => {
      const stored = persons.find((p) => p.ha_person === s.entity_id);
      return {
        key: stored?.id ?? s.entity_id,
        storeId: stored?.id ?? null,
        name: s.attributes.friendly_name ?? s.entity_id,
        picture: s.attributes.entity_picture ?? null,
        isMe: s.attributes.user_id === hass.user?.id,
      };
    });
  for (const p of persons) {
    if (!p.ha_person) people.push({ key: p.id, storeId: p.id, name: p.name, picture: null, isMe: false });
  }
  return people.sort((a, b) => b.isMe - a.isMe || a.name.localeCompare(b.name));
}
