import en from "./i18n/en.js";
import fr from "./i18n/fr.js";

// A language is one file in i18n/, keyed by its code; a missing string falls back to English.
const strings = { en, fr };

export function language(hass) {
  const code = hass?.language?.split("-")[0];
  return code in strings ? code : "en";
}

export function t(hass, key, vars = {}) {
  const text = strings[language(hass)][key] ?? strings.en[key] ?? key;
  return text.replace(/\{(\w+)\}/g, (_, name) => vars[name] ?? "");
}
