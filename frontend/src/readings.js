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
  { key: "hrv_sdnn", metrics: ["hrv_sdnn"], digits: 0, unit: "ms" },
  { key: "weight", metrics: ["weight"], digits: 1, unit: "kg" },
  { key: "body_fat", metrics: ["body_fat"], digits: 1, unit: "%" },
  { key: "fat_mass", metrics: ["fat_mass"], digits: 1, unit: "kg" },
  { key: "muscle_mass", metrics: ["muscle_mass"], digits: 1, unit: "kg" },
  { key: "bone_mass", metrics: ["bone_mass"], digits: 1, unit: "kg" },
  { key: "pulse_wave_velocity", metrics: ["pulse_wave_velocity"], digits: 1, unit: "m/s" },
  { key: "vo2_max", metrics: ["vo2_max"], digits: 0, unit: "mL/kg/min" },
  { key: "steps", metrics: ["steps"], digits: 0, unit: "", daily: true },
  { key: "sleep_session", metrics: ["sleep_session"], duration: true, daily: true },
];

/** The board row a metric belongs to. */
export const rowOf = (metric) => ROWS.find((row) => row.metrics.includes(metric));

/** A metric's name, blood pressure halves included. */
export const metricLabel = (metric, t) =>
  metric.startsWith("blood_pressure") ? t(metric) : t(rowOf(metric)?.key ?? metric);

/** Where readings came from, such as "Apple Health (Withings)" for an app behind an import. */
export function originLabel(origin, t) {
  const cut = origin.indexOf("/");
  const source = cut < 0 ? origin : origin.slice(0, cut);
  const name = source === "apple_health" ? t("appleHealth") : (SOURCE_NAMES[source] ?? source);
  return cut < 0 ? name : `${name} (${origin.slice(cut + 1)})`;
}

/** Values of one row as text, such as "120/80" or "7 h 05". */
export function formatValues(row, values, lang) {
  if (row.duration) {
    const minutes = Math.round(values[0]);
    return `${Math.floor(minutes / 60)} h ${String(minutes % 60).padStart(2, "0")}`;
  }
  const format = new Intl.NumberFormat(lang, { minimumFractionDigits: row.digits, maximumFractionDigits: row.digits });
  return values.map((v) => (v == null ? "-" : format.format(v))).join("/");
}

/** The latest reading of one row for one person, or null. */
export function cell(latest, personId, row, lang) {
  const found = row.metrics.map((m) => latest.find((r) => r.person_id === personId && r.metric === m));
  if (!found[0]) return null;
  const format = new Intl.NumberFormat(lang, {
    minimumFractionDigits: row.digits,
    maximumFractionDigits: row.digits,
  });
  if (row.duration) {
    const minutes = Math.round(found[0].value);
    return {
      value: `${Math.floor(minutes / 60)} h ${String(minutes % 60).padStart(2, "0")}`,
      unit: "",
      at: new Date(found[0].measured_at),
    };
  }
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
        haPerson: s.entity_id,
        name: s.attributes.friendly_name ?? s.entity_id,
        picture: s.attributes.entity_picture ?? null,
        isMe: s.attributes.user_id === hass.user?.id,
      };
    });
  for (const p of persons) {
    if (!p.ha_person) people.push({ key: p.id, storeId: p.id, haPerson: null, name: p.name, picture: null, isMe: false });
  }
  return people.sort((a, b) => b.isMe - a.isMe || a.name.localeCompare(b.name));
}

export const SOURCE_NAMES = { braun: "Braun", withings: "Withings", google_health: "Google Health", fitbit: "Fitbit", garmin_connect: "Garmin" };
