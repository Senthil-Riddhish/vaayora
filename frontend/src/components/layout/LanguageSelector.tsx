import { useTranslation } from "react-i18next";

import { LANGUAGES, currentLanguage } from "../../i18n";

/**
 * English | हिन्दी toggle. Switching updates every string instantly (no reload) and is remembered.
 * Each label is written in its own script and marked with `lang` for screen readers.
 */
export function LanguageSelector() {
  const { t, i18n } = useTranslation();
  const active = currentLanguage();

  return (
    <div
      role="group"
      aria-label={t("language.label")}
      className="inline-flex items-center rounded-full border border-hairline p-0.5"
    >
      {LANGUAGES.map((language) => {
        const selected = language === active;
        return (
          <button
            key={language}
            type="button"
            lang={language}
            aria-pressed={selected}
            onClick={() => void i18n.changeLanguage(language)}
            className={[
              "min-h-11 rounded-full px-3 text-button-sm transition-colors duration-150 motion-reduce:transition-none",
              selected ? "bg-ink text-canvas" : "text-muted hover:text-ink",
            ].join(" ")}
          >
            {t(`language.${language}`)}
          </button>
        );
      })}
    </div>
  );
}
