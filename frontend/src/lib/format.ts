import { currentLanguage, locale } from "../i18n";

/** Formatting only — never computes AQI or health values (those come from the API). */

export function formatNumber(value: number, maximumFractionDigits = 0): string {
  return new Intl.NumberFormat(locale(currentLanguage()), { maximumFractionDigits }).format(value);
}

export function formatHour(iso: string, timeZone?: string): string {
  return new Intl.DateTimeFormat(locale(currentLanguage()), {
    hour: "numeric",
    minute: "2-digit",
    ...(timeZone ? { timeZone } : {}),
  }).format(new Date(iso));
}

export function formatDayHour(iso: string, timeZone?: string): string {
  return new Intl.DateTimeFormat(locale(currentLanguage()), {
    weekday: "short",
    hour: "numeric",
    ...(timeZone ? { timeZone } : {}),
  }).format(new Date(iso));
}

export function formatLongDate(date: Date): string {
  return new Intl.DateTimeFormat(locale(currentLanguage()), {
    weekday: "long",
    day: "numeric",
    month: "long",
  }).format(date);
}

/** "12 minutes ago", "3 hours ago" in the active language. */
export function formatRelative(iso: string, now: Date = new Date()): string {
  const minutes = Math.round((new Date(iso).getTime() - now.getTime()) / 60_000);
  const rtf = new Intl.RelativeTimeFormat(locale(currentLanguage()), { numeric: "auto" });
  if (Math.abs(minutes) < 60) return rtf.format(minutes, "minute");
  const hours = Math.round(minutes / 60);
  if (Math.abs(hours) < 48) return rtf.format(hours, "hour");
  return rtf.format(Math.round(hours / 24), "day");
}
