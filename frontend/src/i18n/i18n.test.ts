import { describe, expect, it } from "vitest";

import en from "./en.json";
import hi from "./hi.json";
import i18n, { isLanguage, locale, readStoredLanguage } from "./index";

type Tree = { [key: string]: string | Tree };

function flatten(tree: Tree, prefix = ""): Record<string, string> {
  return Object.entries(tree).reduce<Record<string, string>>((acc, [key, value]) => {
    const path = prefix ? `${prefix}.${key}` : key;
    return typeof value === "string"
      ? { ...acc, [path]: value }
      : { ...acc, ...flatten(value, path) };
  }, {});
}

const enKeys = flatten(en);
const hiKeys = flatten(hi);

describe("translations", () => {
  it("has exactly the same keys in English and Hindi", () => {
    expect(Object.keys(hiKeys).sort()).toEqual(Object.keys(enKeys).sort());
  });

  it("has no empty strings", () => {
    const empty = [...Object.entries(enKeys), ...Object.entries(hiKeys)].filter(
      ([, value]) => value.trim() === "",
    );
    expect(empty).toEqual([]);
  });

  it("uses the same {{placeholders}} in both languages", () => {
    const placeholders = (text: string) => (text.match(/{{\w+}}/g) ?? []).sort();
    const mismatched = Object.keys(enKeys).filter(
      (key) =>
        JSON.stringify(placeholders(enKeys[key] ?? "")) !==
        JSON.stringify(placeholders(hiKeys[key] ?? "")),
    );
    expect(mismatched).toEqual([]);
  });

  it("writes Hindi text in Devanagari (except names and endonyms)", () => {
    // Endonyms, chemical symbols, units and pure punctuation are written the same in Hindi.
    const allowedLatin = new Set([
      "language.en",
      "pollutants.pm2_5",
      "pollutants.pm10",
      "pollutants.no2",
      "pollutants.so2",
      "pollutants.co",
      "pollutants.o3",
      "pollutants.ugm3",
      "pollutants.mgm3",
      "weather.celsius",
      "weather.unknown",
      "forecast.noData",
      "advice.bestTimeValue",
      "forecast.colAqi",
      "plans.sourceName.open_meteo",
      "plans.sourceName.openaq",
    ]);
    const latinOnly = Object.entries(hiKeys).filter(
      ([key, value]) => !allowedLatin.has(key) && !/[ऀ-ॿ]/.test(value),
    );
    expect(latinOnly).toEqual([]);
  });
});

describe("language helpers", () => {
  it("defaults to English", () => {
    expect(readStoredLanguage()).toBe("en");
    expect(i18n.language).toBe("en");
  });

  it("ignores unknown stored values", () => {
    window.localStorage.setItem("vaayora.language", "fr");
    expect(readStoredLanguage()).toBe("en");
  });

  it("remembers Hindi and updates <html lang>", async () => {
    await i18n.changeLanguage("hi");
    expect(document.documentElement.lang).toBe("hi");
    expect(readStoredLanguage()).toBe("hi");
  });

  it("validates languages and maps locales", () => {
    expect(isLanguage("hi")).toBe(true);
    expect(isLanguage("xx")).toBe(false);
    expect(locale("hi")).toBe("hi-IN");
    expect(locale("en")).toBe("en-IN");
  });
});
