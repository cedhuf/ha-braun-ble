const strings = {
  en: {
    you: "You",
    back: "Back",
    menu: "Menu",
    household: "Household",
    emptyTitle: "No measurements yet",
    emptyBody:
      "Readings will appear here as soon as a device or a health integration is linked to Local Health. They stay in your Home Assistant, with no time limit.",
    personEmptyTitle: "No measurements for {name} yet",
    personEmptyBody:
      "Their readings will appear here, with their course over time, once a device or an integration is attributed to them.",
    noPersons: "No one in the household yet",
    noPersonsBody: "Add people in Settings, People. Each one gets a column here.",
    error: "Local Health did not answer. Check that the integration is loaded, then reload this page.",
    now: "now",
    min: "{n} min",
    hour: "{n} h",
    day: "{n} d",
    temperature: "Temperature",
    blood_pressure: "Blood pressure",
    pulse: "Pulse",
    heart_rate: "Heart rate",
    resting_heart_rate: "Resting heart rate",
    spo2: "SpO₂",
    respiratory_rate: "Respiratory rate",
    hrv_rmssd: "HRV",
    weight: "Weight",
    body_fat: "Body fat",
    steps: "Steps",
    sleep_session: "Sleep",
  },
  fr: {
    you: "Vous",
    back: "Retour",
    menu: "Menu",
    household: "Foyer",
    emptyTitle: "Aucune mesure pour l'instant",
    emptyBody:
      "Les mesures apparaîtront ici dès qu'un appareil ou une intégration santé sera relié à Local Health. Elles restent dans votre Home Assistant, sans limite de durée.",
    personEmptyTitle: "Aucune mesure pour {name}",
    personEmptyBody:
      "Ses mesures apparaîtront ici, avec leur évolution dans le temps, dès qu'un appareil ou une intégration lui sera attribué.",
    noPersons: "Personne dans le foyer pour l'instant",
    noPersonsBody: "Ajoutez des personnes dans Paramètres, Personnes. Chacune aura sa colonne ici.",
    error:
      "Local Health n'a pas répondu. Vérifiez que l'intégration est chargée, puis rechargez cette page.",
    now: "à l'instant",
    min: "{n} min",
    hour: "{n} h",
    day: "{n} j",
    temperature: "Température",
    blood_pressure: "Tension",
    pulse: "Pouls",
    heart_rate: "Fréquence cardiaque",
    resting_heart_rate: "FC au repos",
    spo2: "SpO₂",
    respiratory_rate: "Fréquence respiratoire",
    hrv_rmssd: "VFC",
    weight: "Poids",
    body_fat: "Masse grasse",
    steps: "Pas",
    sleep_session: "Sommeil",
  },
};

export function language(hass) {
  return hass?.language?.startsWith("fr") ? "fr" : "en";
}

export function t(hass, key, vars = {}) {
  const text = strings[language(hass)][key] ?? strings.en[key] ?? key;
  return text.replace(/\{(\w+)\}/g, (_, name) => vars[name] ?? "");
}
