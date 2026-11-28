import i18n, { type BackendModule } from "i18next";
import { initReactI18next } from "react-i18next";

import en from "./en.json";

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

/**
 * English is built in; Hindi text is a separate file fetched the first time Hindi is used,
 * so English readers never download it (keeps the first load under budget).
 */
const lazyHindi: BackendModule = {
  type: "backend",
  init() {},
  read(language, _namespace, callback) {
    if (language !== "hi") {
      callback(null, language === "en" ? en : {});
      return;
    }
    import("./hi.json").then(
      (module) => callback(null, module.default),
      (error: unknown) => callback(error instanceof Error ? error : String(error), null),
    );
  },
};

/** Resolves once the starting language's text is available (immediately for English). */
export const i18nReady = i18n
  .use(lazyHindi)
  .use(initReactI18next)
  .init({
    resources: { en: { translation: en } },
    partialBundledLanguages: true,
    lng: readStoredLanguage(),
    fallbackLng: DEFAULT_LANGUAGE,
    supportedLngs: [...LANGUAGES],
    interpolation: { escapeValue: false },
    // Never suspend: while Hindi loads after a switch, English stays on screen.
    react: { useSuspense: false },
  });

applyToDocument(isLanguage(i18n.language) ? i18n.language : DEFAULT_LANGUAGE);

// Offline or a failed download: show English rather than English text marked lang="hi".
i18n.on("failedLoading", (language) => {
  if (language === "hi" && i18n.language === "hi") void i18n.changeLanguage(DEFAULT_LANGUAGE);
});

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
