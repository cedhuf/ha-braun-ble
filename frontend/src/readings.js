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
  { key: "walking_heart_rate", metrics: ["walking_heart_rate"], digits: 0, unit: "bpm" },
  { key: "wrist_temperature", metrics: ["wrist_temperature"], digits: 1, unit: "°C" },
  { key: "breathing_disturbances", metrics: ["breathing_disturbances"], digits: 1, unit: "/h" },
  { key: "apnea_hypopnea_index", metrics: ["apnea_hypopnea_index"], digits: 1, unit: "/h", daily: true },
  { key: "weight", metrics: ["weight"], digits: 1, unit: "kg" },
  { key: "body_fat", metrics: ["body_fat"], digits: 1, unit: "%" },
  { key: "fat_mass", metrics: ["fat_mass"], digits: 1, unit: "kg" },
  { key: "muscle_mass", metrics: ["muscle_mass"], digits: 1, unit: "kg" },
  { key: "bone_mass", metrics: ["bone_mass"], digits: 1, unit: "kg" },
  { key: "lean_body_mass", metrics: ["lean_body_mass"], digits: 1, unit: "kg" },
  { key: "bmi", metrics: ["bmi"], digits: 1, unit: "kg/m²" },
  { key: "height", metrics: ["height"], digits: 0, unit: "cm" },
  { key: "pulse_wave_velocity", metrics: ["pulse_wave_velocity"], digits: 1, unit: "m/s" },
  { key: "vo2_max", metrics: ["vo2_max"], digits: 0, unit: "mL/kg/min" },
  { key: "steps", metrics: ["steps"], digits: 0, unit: "", daily: true },
  { key: "active_energy", metrics: ["active_energy"], digits: 0, unit: "kcal", daily: true },
  { key: "distance", metrics: ["distance"], digits: 1, unit: "km", daily: true },
  { key: "floors", metrics: ["floors"], digits: 0, unit: "", daily: true },
  { key: "sleep_session", metrics: ["sleep_session"], duration: true, daily: true },
  { key: "sleep_score", metrics: ["sleep_score"], digits: 0, unit: "", daily: true },
  { key: "readiness", metrics: ["readiness"], digits: 0, unit: "", daily: true },
  { key: "cardio_load", metrics: ["cardio_load"], digits: 0, unit: "", daily: true },
  { key: "skin_temperature", metrics: ["skin_temperature"], digits: 1, unit: "°C" },
  { key: "body_water", metrics: ["body_water"], digits: 1, unit: "kg" },
  { key: "extracellular_water", metrics: ["extracellular_water"], digits: 1, unit: "kg" },
  { key: "intracellular_water", metrics: ["intracellular_water"], digits: 1, unit: "kg" },
  { key: "visceral_fat", metrics: ["visceral_fat"], digits: 1, unit: "" },
  { key: "vascular_age", metrics: ["vascular_age"], digits: 0, unit: "" },
  { key: "metabolic_age", metrics: ["metabolic_age"], digits: 0, unit: "" },
  { key: "basal_metabolic_rate", metrics: ["basal_metabolic_rate"], digits: 0, unit: "kcal" },
  { key: "electrodermal_activity", metrics: ["electrodermal_activity"], digits: 0, unit: "%" },
  { key: "electrodermal_activity_left", metrics: ["electrodermal_activity_left"], digits: 0, unit: "%" },
  { key: "electrodermal_activity_right", metrics: ["electrodermal_activity_right"], digits: 0, unit: "%" },
  { key: "sleep_in_bed", metrics: ["sleep_in_bed"], duration: true, daily: true },
  { key: "sleep_latency", metrics: ["sleep_latency"], duration: true, daily: true },
  { key: "sleep_after_wake", metrics: ["sleep_after_wake"], duration: true, daily: true },
  { key: "sleep_efficiency", metrics: ["sleep_efficiency"], digits: 0, unit: "%", daily: true },
  { key: "sleep_wake_count", metrics: ["sleep_wake_count"], digits: 0, unit: "", daily: true },
  { key: "sleep_out_of_bed_count", metrics: ["sleep_out_of_bed_count"], digits: 0, unit: "", daily: true },
  { key: "sleep_rem_count", metrics: ["sleep_rem_count"], digits: 0, unit: "", daily: true },
  { key: "sleep_heart_rate", metrics: ["sleep_heart_rate"], digits: 0, unit: "bpm", daily: true },
  { key: "sleep_heart_rate_min", metrics: ["sleep_heart_rate_min"], digits: 0, unit: "bpm", daily: true },
  { key: "sleep_heart_rate_max", metrics: ["sleep_heart_rate_max"], digits: 0, unit: "bpm", daily: true },
  { key: "sleep_hrv_start", metrics: ["sleep_hrv_start"], digits: 0, unit: "ms", daily: true },
  { key: "sleep_hrv_end", metrics: ["sleep_hrv_end"], digits: 0, unit: "ms", daily: true },
  { key: "respiratory_rate_min", metrics: ["respiratory_rate_min"], digits: 0, unit: "/min", daily: true },
  { key: "respiratory_rate_max", metrics: ["respiratory_rate_max"], digits: 0, unit: "/min", daily: true },
  { key: "breathing_intensity", metrics: ["breathing_intensity"], digits: 0, unit: "", daily: true },
  { key: "snoring", metrics: ["snoring"], duration: true, daily: true },
  { key: "snoring_episodes", metrics: ["snoring_episodes"], digits: 0, unit: "", daily: true },
  { key: "total_energy", metrics: ["total_energy"], digits: 0, unit: "kcal", daily: true },
  { key: "elevation", metrics: ["elevation"], digits: 0, unit: "m", daily: true },
  { key: "activity_light", metrics: ["activity_light"], duration: true, daily: true },
  { key: "activity_moderate", metrics: ["activity_moderate"], duration: true, daily: true },
  { key: "activity_vigorous", metrics: ["activity_vigorous"], duration: true, daily: true },
  { key: "activity_active", metrics: ["activity_active"], duration: true, daily: true },
  { key: "sedentary", metrics: ["sedentary"], duration: true, daily: true },
  { key: "zone_minutes", metrics: ["zone_minutes"], digits: 0, unit: "min", daily: true },
  { key: "zone_fat_burn", metrics: ["zone_fat_burn"], digits: 0, unit: "min", daily: true },
  { key: "zone_cardio", metrics: ["zone_cardio"], digits: 0, unit: "min", daily: true },
  { key: "zone_peak", metrics: ["zone_peak"], digits: 0, unit: "min", daily: true },
  { key: "water_intake", metrics: ["water_intake"], digits: 1, unit: "L", daily: true },
  { key: "energy_intake", metrics: ["energy_intake"], digits: 0, unit: "kcal", daily: true },
  { key: "fat_energy", metrics: ["fat_energy"], digits: 0, unit: "kcal", daily: true },
  { key: "fat", metrics: ["fat"], digits: 0, unit: "g", daily: true },
  { key: "carbohydrates", metrics: ["carbohydrates"], digits: 0, unit: "g", daily: true },
  { key: "protein", metrics: ["protein"], digits: 0, unit: "g", daily: true },
  { key: "fiber", metrics: ["fiber"], digits: 0, unit: "g", daily: true },
  { key: "sugar", metrics: ["sugar"], digits: 0, unit: "g", daily: true },
  { key: "sodium", metrics: ["sodium"], digits: 1, unit: "g", daily: true },
];

// File formats that can be imported, and the name of each.
export const IMPORTS = { apple_health: "appleHealth", google_takeout: "googleHealth" };

/** The board row a metric belongs to. */
export const rowOf = (metric) => ROWS.find((row) => row.metrics.includes(metric));

/** A metric's name, blood pressure halves included. */
export const metricLabel = (metric, t) =>
  metric.startsWith("blood_pressure") ? t(metric) : t(rowOf(metric)?.key ?? metric);

/** Where readings came from, such as "Apple Health (Withings)" for an app behind an import. */
export function originLabel(origin, t) {
  const cut = origin.indexOf("/");
  const source = cut < 0 ? origin : origin.slice(0, cut);
  const name = source.startsWith("apple_health") ? t("appleHealth") : source === "google_takeout" ? t(IMPORTS.google_takeout) : (SOURCE_NAMES[source] ?? source);
  return cut < 0 ? name : `${name} (${origin.slice(cut + 1).replace("/", ", ")})`;
}

/** Values of one row as text, such as "120/80" or "7 h 05". */
export function formatValues(row, values, lang) {
  if (row.duration) {
    const minutes = Math.round(values[0]);
    if (minutes < 60) return `${minutes} min`;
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

/** Names of integrations and drivers by origin, filled from HA when the panel loads. */
export const SOURCE_NAMES = {};

/** Icon name and colour of each row, shared by every page. */
export const LOOKS = {
  temperature: ["thermometer", "orange"],
  blood_pressure: ["heartPulse", "red"],
  pulse: ["heart", "pink"],
  heart_rate: ["heart", "pink"],
  resting_heart_rate: ["heart", "pink"],
  readiness: ["pulse", "green"],
  cardio_load: ["heart", "orange"],
  spo2: ["water", "blue"],
  respiratory_rate: ["lungs", "cyan"],
  hrv_rmssd: ["pulse", "pink"],
  hrv_sdnn: ["pulse", "pink"],
  weight: ["scale", "teal"],
  body_fat: ["percent", "teal"],
  fat_mass: ["percent", "teal"],
  muscle_mass: ["arm", "teal"],
  bone_mass: ["bone", "teal"],
  pulse_wave_velocity: ["pulse", "red"],
  vo2_max: ["run", "green"],
  steps: ["shoe", "green"],
  active_energy: ["fire", "orange"],
  distance: ["map", "green"],
  floors: ["stairs", "green"],
  lean_body_mass: ["arm", "teal"],
  bmi: ["scale", "teal"],
  height: ["ruler", "teal"],
  walking_heart_rate: ["heart", "pink"],
  wrist_temperature: ["thermometer", "violet"],
  breathing_disturbances: ["lungs", "violet"],
  apnea_hypopnea_index: ["lungs", "violet"],
  sleep_score: ["sleep", "violet"],
  sleep_session: ["sleep", "violet"],
  skin_temperature: ["thermometer", "orange"],
  body_water: ["water", "teal"],
  extracellular_water: ["water", "teal"],
  intracellular_water: ["water", "teal"],
  visceral_fat: ["percent", "teal"],
  vascular_age: ["heartPulse", "red"],
  metabolic_age: ["fire", "teal"],
  basal_metabolic_rate: ["fire", "teal"],
  electrodermal_activity: ["pulse", "teal"],
  electrodermal_activity_left: ["pulse", "teal"],
  electrodermal_activity_right: ["pulse", "teal"],
  sleep_in_bed: ["sleep", "violet"],
  sleep_latency: ["sleep", "violet"],
  sleep_after_wake: ["sleep", "violet"],
  sleep_efficiency: ["sleep", "violet"],
  sleep_wake_count: ["sleep", "violet"],
  sleep_out_of_bed_count: ["sleep", "violet"],
  sleep_rem_count: ["sleep", "violet"],
  sleep_heart_rate: ["heart", "violet"],
  sleep_heart_rate_min: ["heart", "violet"],
  sleep_heart_rate_max: ["heart", "violet"],
  sleep_hrv_start: ["pulse", "violet"],
  sleep_hrv_end: ["pulse", "violet"],
  respiratory_rate_min: ["lungs", "violet"],
  respiratory_rate_max: ["lungs", "violet"],
  breathing_intensity: ["lungs", "violet"],
  snoring: ["lungs", "violet"],
  snoring_episodes: ["lungs", "violet"],
  total_energy: ["fire", "orange"],
  elevation: ["stairs", "green"],
  activity_light: ["run", "green"],
  activity_moderate: ["run", "green"],
  activity_vigorous: ["run", "green"],
  activity_active: ["run", "green"],
  sedentary: ["run", "green"],
  zone_minutes: ["heart", "green"],
  zone_fat_burn: ["heart", "green"],
  zone_cardio: ["heart", "green"],
  zone_peak: ["heart", "green"],
  water_intake: ["water", "blue"],
  energy_intake: ["food", "orange"],
  fat_energy: ["food", "orange"],
  fat: ["food", "orange"],
  carbohydrates: ["food", "orange"],
  protein: ["food", "orange"],
  fiber: ["food", "orange"],
  sugar: ["food", "orange"],
  sodium: ["food", "orange"],
};

// Rows whose change over the period means more than their average.
const TRENDING = new Set(["weight", "body_fat", "fat_mass", "muscle_mass", "bone_mass", "body_water", "extracellular_water", "intracellular_water", "visceral_fat"]);
export const FEVER = 38;

const STAGE_METRICS = { awake: "sleep_awake", rem: "sleep_rem", core: "sleep_light", deep: "sleep_deep" };
/** A moment as its local date, "2026-12-12". */
export const localDay = (at) => new Date(at).toLocaleDateString("sv");

/** Minutes per stage of a night: from its timeline, or else from the stage totals integrations give. */
export function stageTotals(night, valueOf) {
  const totals = {};
  if (night) {
    for (const [a, b, stage] of night.segments) totals[stage] = (totals[stage] ?? 0) + (b - a) / 60000;
    return totals;
  }
  for (const [stage, metric] of Object.entries(STAGE_METRICS)) {
    const value = valueOf(metric);
    if (value) totals[stage] = value;
  }
  return totals;
}

/** A person's last night: its timeline when the stored one is that night, and minutes per stage. */
export function lastNight(night, latest, personId) {
  const last = latest.find((r) => r.person_id === personId && r.metric === "sleep_session");
  if (!last) return { night: null, totals: {} };
  const day = localDay(last.measured_at);
  const own = night?.night === day ? night : null;
  const valueOf = (metric) => {
    const r = latest.find((r) => r.person_id === personId && r.metric === metric);
    return r && localDay(r.measured_at) === day ? r.value : null;
  };
  return { night: own, totals: stageTotals(own, valueOf) };
}

/** A status badge for a reading, or null: fever, or the European blood pressure category. */
export function status(row, values, at, now) {
  if (row.key === "temperature" && values[0] >= FEVER && now - at < 86400000) return { key: "fever", tone: "hot" };
  if (row.key === "blood_pressure" && values[1] != null) {
    const [s, d] = values;
    if (s >= 140 || d >= 90) return { key: "bpHigh", tone: "hot" };
    if (s >= 130 || d >= 85) return { key: "bpHighNormal", tone: "mid" };
    if (s < 120 && d < 80) return { key: "bpOptimal", tone: "ok" };
    return { key: "bpNormal", tone: "ok" };
  }
  return null;
}

const mean = (values) => values.reduce((a, b) => a + b, 0) / values.length;

/** What a tile says under its chart, from the points of the period; whole reads daily rows over it too. */
export function summary(row, points, span, t, lang, whole = false) {
  const series = row.metrics.map((m) => points[m] ?? []);
  if (!series[0].length) return "";
  if (row.daily && whole) {
    const value = formatValues(row, [mean(series[0].map(([, v]) => v))], lang);
    return t(row.duration ? "meanPerNight" : "meanPerDay", { value, span });
  }
  if (row.daily) {
    const last = series[0].slice(-7).map(([, v]) => v);
    return t(row.duration ? "meanNights" : "meanDays", { value: formatValues(row, [mean(last)], lang), n: last.length });
  }
  if (TRENDING.has(row.key) && series[0].length > 1) {
    const change = series[0].at(-1)[1] - series[0][0][1];
    const text = new Intl.NumberFormat(lang, { maximumFractionDigits: row.digits, signDisplay: "exceptZero" }).format(change);
    return t("changeOver", { value: `${text} ${row.unit}`, span });
  }
  return t("meanOver", { value: formatValues(row, series.map((s) => (s.length ? mean(s.map(([, v]) => v)) : null)), lang), span });
}

/** The tile chart of a row: kind and data for Spark; whole shows daily rows over the period, by week past 9 weeks. */
export function sparkOf(row, points, whole = false, limit = 16) {
  const first = points[row.metrics[0]] ?? [];
  if (row.daily && whole) {
    let values = first.map(([, v]) => v);
    if (values.length > 63) {
      const weeks = [];
      for (let end = values.length; end > 0; end -= 7) weeks.unshift(mean(values.slice(Math.max(0, end - 7), end)));
      values = weeks;
    }
    return values.length ? { kind: "bars", data: { values, mean: mean(values) } } : null;
  }
  if (row.daily) {
    const values = first.slice(-7).map(([, v]) => v);
    return values.length ? { kind: "bars", data: { values, mean: mean(values) } } : null;
  }
  if (row.metrics.length === 2) {
    const other = new Map((points[row.metrics[1]] ?? []).map(([at, v]) => [at, v]));
    const pairs = first.filter(([at]) => other.has(at)).slice(-limit).map(([at, v]) => [v, other.get(at)]);
    return pairs.length ? { kind: "pressure", data: pairs } : null;
  }
  return first.length > 1 ? { kind: "line", data: first } : null;
}

export const USER_DATA = "local_health";

/** Themes of the trends, each row in one; a group's first row in the chosen order gets the large card. */
export const GROUPS = [
  { key: "heart", rows: ["blood_pressure", "resting_heart_rate", "readiness", "hrv_rmssd", "hrv_sdnn", "pulse", "heart_rate", "walking_heart_rate", "pulse_wave_velocity"] },
  { key: "body", rows: ["weight", "body_fat", "lean_body_mass", "fat_mass", "muscle_mass", "bone_mass", "bmi", "height", "vo2_max", "body_water", "extracellular_water", "intracellular_water", "visceral_fat", "vascular_age", "metabolic_age", "basal_metabolic_rate", "electrodermal_activity", "electrodermal_activity_left", "electrodermal_activity_right"] },
  { key: "activity", rows: ["steps", "active_energy", "distance", "floors", "total_energy", "elevation", "activity_active", "activity_light", "activity_moderate", "activity_vigorous", "sedentary", "zone_minutes", "zone_fat_burn", "zone_cardio", "zone_peak", "cardio_load"] },
  { key: "sleep", rows: ["sleep_session", "sleep_score", "sleep_in_bed", "sleep_latency", "sleep_after_wake", "sleep_efficiency", "sleep_wake_count", "sleep_out_of_bed_count", "sleep_rem_count", "sleep_heart_rate", "sleep_heart_rate_min", "sleep_heart_rate_max", "sleep_hrv_start", "sleep_hrv_end", "apnea_hypopnea_index", "breathing_disturbances", "breathing_intensity", "respiratory_rate_min", "respiratory_rate_max", "snoring", "snoring_episodes"] },
  { key: "breath", rows: ["spo2", "respiratory_rate", "temperature", "wrist_temperature", "skin_temperature"] },
  { key: "nutrition", rows: ["water_intake", "energy_intake", "fat_energy", "fat", "carbohydrates", "protein", "fiber", "sugar", "sodium"] },
];

/** Rows in the order chosen on the person pages, hidden ones left out unless asked. */
export function sortRows(rows, layout, withHidden = false) {
  const rank = (key) => {
    const i = layout.order.indexOf(key);
    return i === -1 ? layout.order.length + ROWS.findIndex((r) => r.key === key) : i;
  };
  return [...rows].filter((r) => withHidden || !layout.hidden.includes(r.key)).sort((a, b) => rank(a.key) - rank(b.key));
}
