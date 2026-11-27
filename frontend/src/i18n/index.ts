import i18n from "i18next";
import { initReactI18next } from "react-i18next";

import en from "./en.json";
import hi from "./hi.json";

export const LANGUAGES = ["en", "hi"] as const;
export type Language = (typeof LANGUAGES)[number];
export const DEFAULT_LANGUAGE: Language = "en";

const STORAGE_KEY = "vaayora.language";

export function isLanguage(value: unknown): value is Language {
  return typeof value === "string" && (LANGUAGES as readonly string[]).includes(value);
}

/** Saved choice from this browser; English when nothing (or nothing valid) is stored. */
export function readStoredLanguage(): Language {
  try {
    const stored = window.localStorage.getItem(STORAGE_KEY);
    return isLanguage(stored) ? stored : DEFAULT_LANGUAGE;
  } catch {
    return DEFAULT_LANGUAGE;
  }
}

/** Whether this browser has an explicit language choice saved. */
export function hasStoredLanguage(): boolean {
  try {
    return isLanguage(window.localStorage.getItem(STORAGE_KEY));
  } catch {
    return false;
  }
}

function storeLanguage(language: Language): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, language);
  } catch {
    // Storage blocked (private mode): the choice simply isn't remembered.
  }
}

function applyToDocument(language: Language): void {
  document.documentElement.lang = language;
  if (language === "hi") {
    // Devanagari font is only downloaded when Hindi is actually used.
    void import("@fontsource-variable/noto-sans-devanagari");
  }
}

void i18n.use(initReactI18next).init({
  resources: { en: { translation: en }, hi: { translation: hi } },
  lng: readStoredLanguage(),
  fallbackLng: DEFAULT_LANGUAGE,
  supportedLngs: [...LANGUAGES],
  interpolation: { escapeValue: false },
  initAsync: false,
});

applyToDocument(isLanguage(i18n.language) ? i18n.language : DEFAULT_LANGUAGE);

i18n.on("languageChanged", (language) => {
  if (isLanguage(language)) {
    applyToDocument(language);
    storeLanguage(language);
  }
});

export function currentLanguage(): Language {
  return isLanguage(i18n.language) ? i18n.language : DEFAULT_LANGUAGE;
}

/** BCP-47 locale for Intl formatting (dates, numbers). */
export function locale(language: Language): string {
  return language === "hi" ? "hi-IN" : "en-IN";
}

export default i18n;
