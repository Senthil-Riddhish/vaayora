import { useQuery } from "@tanstack/react-query";
import { LoaderCircle, LocateFixed, MapPin, Search } from "lucide-react";
import { useEffect, useId, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { useTranslation } from "react-i18next";

import { currentLanguage } from "../../i18n";
import { usePlaceName } from "../../lib/usePlaceName";
import { api, type Place } from "../../lib/api";
import { cellCenter, getGpsPosition, type GpsError, type LocationChoice } from "../../lib/location";

export type Day = "today" | "tomorrow";

interface Props {
  location: LocationChoice;
  onLocationChange: (next: LocationChoice) => void;
  /** Omit both to hide the "When" segment (e.g. choosing a home area). */
  day?: Day;
  onDayChange?: (day: Day) => void;
  /** Hide "· place" after "Where" (e.g. when nothing is chosen yet). */
  showCurrent?: boolean;
  /** Accessible name of the round search button (default: "Show air quality"). */
  submitLabel?: string;
}

function useDebounced(value: string, ms: number): string {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setDebounced(value), ms);
    return () => clearTimeout(id);
  }, [value, ms]);
  return debounced;
}

function placeLabel(place: Place): string {
  return [place.name, place.admin1, place.country].filter(Boolean).join(", ");
}

/**
 * design: search-bar-pill — "Where" (city search + GPS) · "When" (today / tomorrow, optional) · orb.
 * Combobox follows the WAI-ARIA APG pattern: focus stays in the input, options are referenced
 * with aria-activedescendant, and the result count is announced.
 */
export function LocationSearchPill({
  location,
  onLocationChange,
  day,
  onDayChange,
  showCurrent = true,
  submitLabel,
}: Props) {
  const { t } = useTranslation();
  const lang = currentLanguage();
  const ids = { input: useId(), list: useId(), status: useId(), when: useId() };
  const [text, setText] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const [gps, setGps] = useState<"idle" | "locating" | GpsError>("idle");
  const inputRef = useRef<HTMLInputElement>(null);

  const query = useDebounced(text.trim(), 300);
  const enabled = query.length >= 2;
  const places = useQuery({
    queryKey: ["places", lang, query.toLowerCase()],
    queryFn: ({ signal }) => api.searchPlaces(query, lang, signal),
    enabled,
    staleTime: 24 * 60 * 60_000,
  });
  const results = enabled ? (places.data ?? []) : [];
  const listOpen = open && enabled && results.length > 0;

  const close = () => {
    setOpen(false);
    setActive(-1);
  };

  const choose = (place: Place) => {
    onLocationChange({
      kind: "search",
      name: place.name,
      region: place.admin1 ?? place.country ?? null,
      lat: place.lat,
      lon: place.lon,
    });
    setText("");
    close();
    setGps("idle");
  };

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "ArrowDown" && results.length) {
      event.preventDefault();
      setOpen(true);
      setActive((i) => (i + 1) % results.length);
    } else if (event.key === "ArrowUp" && results.length) {
      event.preventDefault();
      setOpen(true);
      setActive((i) => (i <= 0 ? results.length - 1 : i - 1));
    } else if (event.key === "Escape") {
      if (!listOpen) setText(""); // second Escape clears the field (APG)
      close();
    }
  };

  const onSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const pick = results[active] ?? results[0];
    if (pick) choose(pick);
    else inputRef.current?.focus();
  };

  const locateMe = async () => {
    if (gps === "locating") return;
    setGps("locating");
    try {
      const { lat, lon } = await getGpsPosition();
      // Only the ~11 km grid-cell centre is stored or sent; the exact fix rides along in
      // memory for this visit only (the map's "You are here" pin).
      onLocationChange({ kind: "gps", name: null, ...cellCenter(lat, lon), here: { lat, lon } });
      setGps("idle");
    } catch (error) {
      setGps(error === "denied" ? "denied" : "unavailable");
    }
  };

  const statusText =
    gps === "locating"
      ? t("location.locating")
      : gps === "denied"
        ? t("location.gpsDenied")
        : gps === "unavailable"
          ? t("location.gpsUnavailable")
          : !enabled
            ? ""
            : places.isFetching
              ? t("location.searching")
              : places.isError
                ? t("location.searchError")
                : results.length === 0
                  ? t("location.noResults")
                  : t("location.resultsCount", { count: results.length });
  const currentPlace = usePlaceName(location);

  return (
    <div>
      <form
        role="search"
        onSubmit={onSubmit}
        // While you type, the bar dims to light grey and "Where" lifts as a white pill (with a
        // mid-grey rim as the visible focus indicator) instead of a heavy black outline.
        className="flex flex-col rounded-md border border-hairline bg-canvas shadow-float transition-colors duration-200 motion-reduce:transition-none has-[input:focus]:bg-surface-soft tablet:flex-row tablet:items-center tablet:rounded-full"
      >
        <div className="relative min-w-0 flex-1 rounded-md px-6 py-3 transition-[background-color,box-shadow] duration-200 motion-reduce:transition-none focus-within:bg-canvas focus-within:shadow-float focus-within:ring-1 focus-within:ring-muted-soft tablet:rounded-full">
          <label htmlFor={ids.input} className="block text-caption text-ink">
            {t("location.where")}
            {showCurrent ? <span className="text-muted"> · {currentPlace}</span> : null}
          </label>
          <input
            ref={inputRef}
            id={ids.input}
            type="text"
            role="combobox"
            aria-expanded={listOpen}
            aria-controls={ids.list}
            aria-autocomplete="list"
            aria-activedescendant={listOpen && active >= 0 ? `${ids.list}-${active}` : undefined}
            aria-describedby={ids.status}
            autoComplete="off"
            value={text}
            placeholder={t("location.searchPlaceholder")}
            onChange={(event) => {
              setText(event.target.value);
              setOpen(true);
              setActive(-1);
            }}
            onFocus={() => setOpen(true)}
            onBlur={close}
            onKeyDown={onKeyDown}
            // The focus ring is drawn on the whole "Where" segment (focus-within) instead.
            className="w-full bg-transparent text-body-md text-ink placeholder:text-muted focus:outline-none"
          />
          <div
            id={ids.list}
            role="listbox"
            aria-label={t("location.resultsLabel")}
            hidden={!listOpen}
            className="absolute inset-x-2 top-full z-30 mt-2 max-h-80 overflow-y-auto rounded-md border border-hairline bg-canvas py-2 shadow-float"
          >
            {results.map((place, index) => (
              <div
                key={`${place.lat},${place.lon}`}
                id={`${ids.list}-${index}`}
                role="option"
                // Focus stays in the input (aria-activedescendant); options are not tab stops.
                tabIndex={-1}
                aria-selected={index === active}
                onMouseDown={(event) => {
                  event.preventDefault();
                  choose(place);
                }}
                className={`flex min-h-11 cursor-pointer items-center gap-3 px-4 text-body-md text-ink ${
                  index === active ? "bg-surface-strong" : "hover:bg-surface-soft"
                }`}
              >
                <MapPin aria-hidden="true" className="size-4 shrink-0" strokeWidth={1.75} />
                {placeLabel(place)}
              </div>
            ))}
          </div>
        </div>

        {day && onDayChange ? (
          <div className="border-t border-hairline-soft px-6 py-3 tablet:border-t-0 tablet:border-l">
            <span id={ids.when} className="block text-caption text-ink">
              {t("location.when")}
            </span>
            <div role="group" aria-labelledby={ids.when} className="mt-1 flex gap-1">
              {(["today", "tomorrow"] as const).map((value) => (
                <button
                  key={value}
                  type="button"
                  aria-pressed={day === value}
                  onClick={() => onDayChange(value)}
                  className={`min-h-11 rounded-full px-4 text-button-sm transition-colors duration-150 motion-reduce:transition-none ${
                    day === value ? "bg-ink text-canvas" : "text-muted hover:text-ink"
                  }`}
                >
                  {t(`location.${value}`)}
                </button>
              ))}
            </div>
          </div>
        ) : null}

        <div className="flex items-center justify-between gap-3 border-t border-hairline-soft px-4 py-3 tablet:border-t-0 tablet:pr-2">
          <button
            type="button"
            onClick={() => void locateMe()}
            // aria-disabled (not native disabled) so keyboard focus is kept while locating. The
            // label never changes (no jump): the icon spins, and "Finding you…" shows below.
            aria-disabled={gps === "locating" || undefined}
            aria-busy={gps === "locating" || undefined}
            className="inline-flex min-h-11 items-center gap-2 rounded-full px-3 text-button-sm text-ink underline-offset-4 hover:underline aria-disabled:text-muted aria-disabled:no-underline"
          >
            {gps === "locating" ? (
              <LoaderCircle
                aria-hidden="true"
                className="size-4 motion-safe:animate-spin"
                strokeWidth={1.75}
              />
            ) : (
              <LocateFixed aria-hidden="true" className="size-4" strokeWidth={1.75} />
            )}
            {t("location.useMyLocation")}
          </button>
          <button
            type="submit"
            aria-label={submitLabel ?? t("location.submit")}
            className="flex size-12 shrink-0 items-center justify-center rounded-full bg-primary text-on-primary transition-colors duration-150 active:bg-primary-active"
          >
            <Search aria-hidden="true" className="size-5" strokeWidth={2} />
          </button>
        </div>
      </form>

      <p id={ids.status} role="status" className="mt-2 min-h-5 text-body-sm text-muted">
        {statusText}
      </p>
    </div>
  );
}
