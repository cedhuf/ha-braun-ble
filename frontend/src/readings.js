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

export const SOURCE_NAMES = { braun: "Braun", withings: "Withings", google_health: "Google Health", fitbit: "Fitbit", garmin_connect: "Garmin" };

/** Icon name and colour of each row, shared by every page. */
export const LOOKS = {
  temperature: ["thermometer", "orange"],
  blood_pressure: ["heartPulse", "red"],
  pulse: ["heart", "pink"],
  heart_rate: ["heart", "pink"],
  resting_heart_rate: ["heart", "pink"],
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
};

// Rows whose change over the period means more than their average.
const TRENDING = new Set(["weight", "body_fat", "fat_mass", "muscle_mass", "bone_mass"]);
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
  { key: "heart", rows: ["blood_pressure", "resting_heart_rate", "hrv_rmssd", "hrv_sdnn", "pulse", "heart_rate", "walking_heart_rate", "pulse_wave_velocity"] },
  { key: "body", rows: ["weight", "body_fat", "lean_body_mass", "fat_mass", "muscle_mass", "bone_mass", "bmi", "height", "vo2_max"] },
  { key: "activity", rows: ["steps", "active_energy", "distance", "floors"] },
  { key: "sleep", rows: ["sleep_session", "sleep_score", "apnea_hypopnea_index", "breathing_disturbances"] },
  { key: "breath", rows: ["spo2", "respiratory_rate", "temperature", "wrist_temperature"] },
];

/** Rows in the order chosen on the person pages, hidden ones left out unless asked. */
export function sortRows(rows, layout, withHidden = false) {
  const rank = (key) => {
    const i = layout.order.indexOf(key);
    return i === -1 ? layout.order.length + ROWS.findIndex((r) => r.key === key) : i;
  };
  return [...rows].filter((r) => withHidden || !layout.hidden.includes(r.key)).sort((a, b) => rank(a.key) - rank(b.key));
}
