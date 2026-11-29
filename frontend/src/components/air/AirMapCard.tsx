import { useQuery } from "@tanstack/react-query";
import { Box, Navigation2, RotateCcw, Square, Table2 } from "lucide-react";
import { Suspense, lazy, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { api, type AirMap, type Category, type MapCell, type MapWind } from "../../lib/api";
import { formatDayHour, formatHour, formatNumber } from "../../lib/format";
import type { LocationChoice } from "../../lib/location";
import { Button } from "../ui/Button";
import { ErrorState } from "../ui/ErrorState";
import { SegmentedToggle } from "../ui/SegmentedToggle";
import type { MapMode } from "./AirMapView";
import { AQI_STYLE } from "./aqiStyle";
import { CategoryBadge } from "./CategoryBadge";

const AirMapView = lazy(() => import("./AirMapView"));
const CATEGORIES: Category[] = ["good", "satisfactory", "moderate", "poor", "very_poor", "severe"];
const FRESH_FOR = 30 * 60_000;
const ANNOUNCE_AFTER_MS = 600;
const DIRECTION_DEG: Record<string, number> = {
  n: 0,
  ne: 45,
  e: 90,
  se: 135,
  s: 180,
  sw: 225,
  w: 270,
  nw: 315,
};

type View = "3d" | "flat" | "table";

function prefersReducedMotion(): boolean {
  return window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
}

/** Slow connection, data saver or a low-memory phone: don't download the map unasked. */
function shouldSaveData(): boolean {
  const nav = navigator as Navigator & {
    connection?: { saveData?: boolean; effectiveType?: string };
    deviceMemory?: number;
  };
  const connection = nav.connection;
  return Boolean(
    connection?.saveData ||
    ["slow-2g", "2g", "3g"].includes(connection?.effectiveType ?? "") ||
    (nav.deviceMemory !== undefined && nav.deviceMemory <= 2),
  );
}

/** Becomes true once the element is near the screen (or at once without IntersectionObserver). */
function useNearScreen<T extends Element>() {
  const ref = useRef<T>(null);
  const [near, setNear] = useState(() => typeof IntersectionObserver === "undefined");
  useEffect(() => {
    const element = ref.current;
    if (near || !element) return;
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) setNear(true);
      },
      { rootMargin: "200px" },
    );
    observer.observe(element);
    return () => observer.disconnect();
  }, [near]);
  return { ref, near };
}

/** The same text, announced only once it has stopped changing (slider dragging). */
function useSettled(text: string, delay = ANNOUNCE_AFTER_MS): string {
  const [settled, setSettled] = useState(text);
  useEffect(() => {
    const timer = window.setTimeout(() => setSettled(text), delay);
    return () => window.clearTimeout(timer);
  }, [text, delay]);
  return settled;
}

/**
 * "Air around you": the 5 x 5 block of ~11 km squares around the chosen place, as a 3D map
 * (or a flat map, or a table), for any hour of the next 3 days. The sentence above the map says
 * what it shows; every value comes from the API (worst / cleanest square, wind, calm included).
 */
export function AirMapCard({ location, place }: { location: LocationChoice; place: string }) {
  const { t } = useTranslation();
  const { ref, near } = useNearScreen<HTMLElement>();
  const query = useQuery({
    queryKey: ["aqi-map", location.lat.toFixed(3), location.lon.toFixed(3)],
    queryFn: ({ signal }) => api.airMap(location.lat, location.lon, signal),
    staleTime: FRESH_FOR,
    enabled: near,
    retry: false,
  });
  return (
    <section ref={ref} aria-labelledby="air-map-title" className="flex flex-col gap-4">
      <div>
        <h2 id="air-map-title" className="text-display-sm text-ink">
          {t("airMap.title")}
        </h2>
        <p className="mt-1 text-body-sm text-muted">{t("airMap.subtitle", { place })}</p>
      </div>
      {!near || query.isPending ? (
        <CardSkeleton />
      ) : query.isError ? (
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      ) : (
        <AirMapBody data={query.data} place={place} />
      )}
    </section>
  );
}

/** Shaped like the finished card, so nothing below it jumps when it loads. */
function CardSkeleton() {
  const block = "rounded-md bg-surface-soft motion-safe:animate-pulse";
  return (
    <div aria-hidden="true" className="flex flex-col gap-4">
      <div className={`h-12 max-w-[70ch] ${block}`} />
      <div className={`h-11 w-72 max-w-full rounded-full ${block}`} />
      <div className={`h-80 tablet:h-[26rem] ${block}`} />
      <div className={`h-36 ${block}`} />
      <div className="grid grid-cols-1 gap-3 tablet:grid-cols-2">
        <div className={`h-28 ${block}`} />
        <div className={`h-28 ${block}`} />
      </div>
    </div>
  );
}

function AirMapBody({ data, place }: { data: AirMap; place: string }) {
  const { t } = useTranslation();
  const tz = data.timezone;
  const [hour, setHour] = useState(0);
  const [saveData] = useState(shouldSaveData);
  const [view, setView] = useState<View>(() =>
    saveData ? "table" : prefersReducedMotion() ? "flat" : "3d",
  );
  const [unavailable, setUnavailable] = useState<"webgl" | "tiles" | null>(null);
  const [attempt, setAttempt] = useState(0);
  const last = data.times.length - 1;
  const at = Math.min(hour, last);
  const time = data.times[at];
  const timeText = at === 0 ? t("airMap.now") : time ? formatDayHour(time, tz) : "";
  const base = summarise(data, at, t);
  const summary = at === 0 ? base : t("airMap.summaryAt", { time: timeText, summary: base });
  const announced = useSettled(summary);
  const wind = data.wind[at];
  const showMap = view !== "table" && unavailable === null;
  const mode: MapMode = view === "flat" ? "flat" : "3d";

  // +1 / +2 / +3 days; the last step is hour 71 of 72, so "+3 days" sits at the end.
  const ticks = [24, 48, 72].filter((h) => h <= last + 1).map((h) => Math.min(h, last));

  return (
    <div className="flex flex-col gap-4">
      <p className="max-w-[70ch] text-title-sm text-ink">{summary}</p>
      <p aria-live="polite" className="sr-only">
        {announced}
      </p>

      {unavailable ? (
        <div className="flex flex-col gap-3 rounded-sm bg-surface-soft p-4 tablet:flex-row tablet:items-center tablet:justify-between">
          <p role="status" className="text-body-sm text-body">
            {t(unavailable === "webgl" ? "airMap.noWebgl" : "airMap.tilesFailed")}
          </p>
          {unavailable === "tiles" ? (
            <Button
              variant="secondary"
              size="sm"
              className="shrink-0"
              onClick={() => {
                setUnavailable(null);
                setAttempt((n) => n + 1);
              }}
            >
              {t("airMap.tryMapAgain")}
            </Button>
          ) : null}
        </div>
      ) : (
        <SegmentedToggle<View>
          label={t("airMap.viewLabel")}
          value={view}
          onChange={setView}
          options={[
            {
              value: "3d",
              label: t("airMap.view3d"),
              icon: <Box aria-hidden="true" className="size-4" strokeWidth={1.75} />,
            },
            {
              value: "flat",
              label: t("airMap.viewFlat"),
              icon: <Square aria-hidden="true" className="size-4" strokeWidth={1.75} />,
            },
            {
              value: "table",
              label: t("airMap.viewTable"),
              icon: <Table2 aria-hidden="true" className="size-4" strokeWidth={1.75} />,
            },
          ]}
        />
      )}

      {saveData && view === "table" && unavailable === null ? (
        <p className="text-caption-sm text-muted">{t("airMap.savingData")}</p>
      ) : null}

      {showMap ? (
        <div>
          <div className="relative">
            <Suspense
              fallback={
                <div className="flex h-80 items-center justify-center rounded-md bg-surface-soft text-body-sm text-muted tablet:h-[26rem]">
                  {t("airMap.loadingMap")}
                </div>
              }
            >
              <AirMapView
                key={attempt}
                data={data}
                hour={at}
                mode={mode}
                label={t("airMap.mapLabel", { place, summary })}
                onUnavailable={setUnavailable}
              />
            </Suspense>
            {wind ? <WindBadge wind={wind} /> : null}
          </div>
          <Legend mode={mode} hasStations={data.stations.length > 0} />
        </div>
      ) : (
        <AreaTable data={data} hour={at} place={place} timeText={timeText} />
      )}

      <div className="flex flex-col gap-2 rounded-md border border-hairline p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-baseline gap-2">
            <label htmlFor="air-map-hour" className="text-caption text-muted">
              {t("airMap.timeLabel")}
            </label>
            <span aria-hidden="true" className="text-title-md text-ink">
              {timeText}
            </span>
          </div>
          {at > 0 ? (
            <Button
              variant="secondary"
              size="sm"
              icon={<RotateCcw aria-hidden="true" className="size-4" strokeWidth={1.75} />}
              onClick={() => setHour(0)}
            >
              {t("airMap.backToNow")}
            </Button>
          ) : null}
        </div>
        <input
          id="air-map-hour"
          type="range"
          min={0}
          max={last}
          step={1}
          value={at}
          aria-valuetext={timeText}
          aria-describedby="air-map-hour-hint"
          onChange={(event) => setHour(Number(event.target.value))}
          className="h-11 w-full cursor-pointer accent-ink"
        />
        <div aria-hidden="true" className="relative h-5 text-caption-sm text-muted">
          <span className="absolute left-0">{t("airMap.now")}</span>
          {ticks.map((h) => (
            <span
              key={h}
              className={`absolute ${h === last ? "right-0" : "-translate-x-1/2"}`}
              style={h === last ? undefined : { left: `${(h / last) * 100}%` }}
            >
              {t(h === 24 ? "airMap.plus24" : h === 48 ? "airMap.plus48" : "airMap.plus72")}
            </span>
          ))}
        </div>
        <p id="air-map-hour-hint" className="text-caption-sm text-muted">
          {t("airMap.sliderHint")}
        </p>
      </div>

      <p className="max-w-[70ch] text-body-sm text-body">
        {t("airMap.estimateNote", { km: formatNumber(data.model_detail_km ?? 44) })}
      </p>

      <Stations data={data} />

      <div className="flex flex-col gap-1 text-caption-sm text-muted">
        <p className="flex flex-wrap items-center gap-2">
          <span>
            {t("airMap.source", {
              source: "Open-Meteo (CAMS global)",
              clock: formatHour(data.fetched_at, tz),
            })}
          </span>
          {data.is_stale ? (
            <span className="rounded-xs border border-ink px-2 py-0.5 text-ink">
              {t("aqi.stale")}
            </span>
          ) : null}
        </p>
        <p>{t("airMap.tilesPrivacy")}</p>
      </div>
    </div>
  );
}

type TFn = ReturnType<typeof useTranslation>["t"];

function areaName(cell: MapCell, t: TFn): string {
  return cell.direction
    ? t("airMap.areaAt", {
        km: formatNumber(cell.distance_km),
        dir: t(`airMap.dir.${cell.direction}`),
      })
    : t("airMap.here");
}

/** The sentence above the map, built from the API's per-hour summary (direction only: the
 * model behind the squares has ~40 km detail, so exact distances would overstate it). */
function summarise(data: AirMap, hour: number, t: TFn): string {
  const s = data.summaries[hour];
  if (!s || s.worst == null || s.cleanest == null) return t("airMap.summaryNone");
  const worst = data.cells[s.worst];
  const clean = data.cells[s.cleanest];
  if (!worst || !clean) return t("airMap.summaryNone");
  const worstCategory = worst.category[hour];
  if (s.same_category && worstCategory) {
    return t("airMap.summarySame", { category: t(`aqi.category.${worstCategory}`) });
  }
  const values = (cell: MapCell) => {
    const category = cell.category[hour];
    return {
      aqi: formatNumber(cell.aqi[hour] ?? 0),
      category: category ? t(`aqi.category.${category}`) : "",
      dir: cell.direction ? t(`airMap.dir.${cell.direction}`) : "",
    };
  };
  const worstText = worst.direction
    ? t("airMap.summaryWorst", values(worst))
    : t("airMap.summaryWorstHere", values(worst));
  const cleanText = clean.direction
    ? t("airMap.summaryCleanest", values(clean))
    : t("airMap.summaryCleanestHere", values(clean));
  return `${worstText} ${cleanText}`;
}

function WindBadge({ wind }: { wind: MapWind }) {
  const { t } = useTranslation();
  if (wind.speed_kmh == null) return null;
  const towards = wind.towards;
  return (
    <p className="pointer-events-none absolute top-3 left-3 flex max-w-[calc(100%-5rem)] items-center gap-2 rounded-full bg-canvas/95 px-3 py-1.5 text-caption text-ink shadow-float">
      {!wind.calm && towards ? (
        <Navigation2
          aria-hidden="true"
          className="size-4 shrink-0"
          strokeWidth={1.75}
          style={{ transform: `rotate(${DIRECTION_DEG[towards] ?? 0}deg)` }}
        />
      ) : null}
      <span>
        {wind.calm || !towards
          ? t("airMap.windCalm")
          : t("airMap.wind", {
              speed: formatNumber(wind.speed_kmh),
              towards: t(`airMap.windTowards.${towards}`),
            })}
      </span>
    </p>
  );
}

function Legend({ mode, hasStations }: { mode: MapMode; hasStations: boolean }) {
  const { t } = useTranslation();
  return (
    <ul className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-caption-sm text-muted">
      <li>{t(mode === "3d" ? "airMap.legendTitle" : "airMap.legendFlat")}</li>
      {CATEGORIES.map((category) => {
        const Icon = AQI_STYLE[category].icon;
        return (
          <li key={category} className="inline-flex items-center gap-1.5">
            <span
              aria-hidden="true"
              className={`inline-block size-3 rounded-xs ring-1 ring-scrim/15 ${AQI_STYLE[category].swatch}`}
            />
            <Icon aria-hidden="true" className="size-3.5 text-ink" strokeWidth={1.75} />
            {t(`aqi.category.${category}`)}
          </li>
        );
      })}
      <li className="inline-flex items-center gap-1.5">
        <span aria-hidden="true" className="inline-block size-3 border-2 border-ink" />
        {t("airMap.legendHere")}
      </li>
      {hasStations ? (
        <li className="inline-flex items-center gap-1.5">
          <span aria-hidden="true" className="inline-block size-3 rounded-full bg-ink" />
          {t("airMap.legendMonitor")}
        </li>
      ) : null}
    </ul>
  );
}

function AreaTable({
  data,
  hour,
  place,
  timeText,
}: {
  data: AirMap;
  hour: number;
  place: string;
  timeText: string;
}) {
  const { t } = useTranslation();
  // Your area first, then nearest first.
  const rows = [...data.cells].sort((a, b) => a.distance_km - b.distance_km);
  return (
    <div
      className="max-h-[26rem] overflow-y-auto rounded-md border border-hairline"
      // A scrollable region must be keyboard-focusable (axe: scrollable-region-focusable).
      // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
      tabIndex={0}
      role="region"
      aria-label={t("airMap.tableCaption", { place, time: timeText })}
    >
      <table className="w-full text-left text-body-sm">
        <caption className="sr-only">{t("airMap.tableCaption", { place, time: timeText })}</caption>
        <thead className="sticky top-0 bg-canvas">
          <tr className="border-b border-hairline text-muted">
            <th scope="col" className="px-3 py-2 font-normal">
              {t("airMap.colArea")}
            </th>
            <th scope="col" className="px-3 py-2 font-normal">
              {t("airMap.colAqi")}
            </th>
            <th scope="col" className="px-3 py-2 font-normal">
              {t("airMap.colCategory")}
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((cell) => {
            const category = cell.category[hour];
            const aqi = cell.aqi[hour];
            return (
              <tr key={cell.grid_cell} className="border-b border-hairline-soft">
                <th scope="row" className="px-3 py-2 font-normal text-ink">
                  {areaName(cell, t)}
                </th>
                <td className="px-3 py-2 text-ink">
                  {aqi != null ? formatNumber(aqi) : t("forecast.noData")}
                </td>
                <td className="px-3 py-2 [&>span]:flex-wrap">
                  {category ? <CategoryBadge category={category} /> : t("forecast.noData")}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function Stations({ data }: { data: AirMap }) {
  const { t } = useTranslation();
  const tz = data.timezone;
  return (
    <div className="flex flex-col gap-3">
      <h3 className="text-title-md text-ink">{t("airMap.stationsTitle")}</h3>
      {!data.stations_available ? (
        <p className="text-body-sm text-muted">{t("airMap.stationsDown")}</p>
      ) : data.stations.length === 0 ? (
        <p className="text-body-sm text-muted">{t("airMap.stationsNone")}</p>
      ) : (
        <>
          <ul className="grid grid-cols-1 gap-3 tablet:grid-cols-2">
            {data.stations.map((station, i) => (
              <li
                key={station.id}
                className="flex flex-col gap-1 rounded-md border border-hairline p-4"
              >
                <span className="flex items-start gap-2 text-body-sm break-words text-ink">
                  {/* Same number as the monitor's dot on the map. */}
                  <span
                    aria-hidden="true"
                    className="flex size-6 shrink-0 items-center justify-center rounded-full bg-ink text-caption-sm text-canvas"
                  >
                    {i + 1}
                  </span>
                  <span className="pt-0.5">{station.name}</span>
                </span>
                <span className="text-title-md text-ink">
                  {t("airMap.stationReading", { value: formatNumber(station.pm25_ugm3) })}
                </span>
                <span className="flex flex-wrap items-center gap-2 text-caption-sm text-muted">
                  {t("airMap.stationWhere", {
                    km: formatNumber(station.distance_km),
                    dir: station.direction ? t(`airMap.dir.${station.direction}`) : "",
                    time: formatHour(station.observed_at, tz),
                  })}
                  {station.is_stale ? (
                    <span className="rounded-xs border border-ink px-2 py-0.5 text-ink">
                      {t("aqi.stale")}
                    </span>
                  ) : null}
                </span>
              </li>
            ))}
          </ul>
          <p className="max-w-[70ch] text-caption-sm text-muted">{t("airMap.stationsNote")}</p>
        </>
      )}
    </div>
  );
}
