import "maplibre-gl/dist/maplibre-gl.css";

import * as maplibregl from "maplibre-gl";
// The map's background worker, served as its own file by Vite.
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";
import { useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";

import type { AirMap, Category } from "../../lib/api";
import { formatNumber } from "../../lib/format";

/**
 * The air map (loaded on demand, its own chunk): OpenFreeMap's light vector style with our
 * data on top. Every number drawn here comes from the API; this file only draws it.
 *
 * - One raised tile per ~11 km cell: colour = CPCB category, height = AQI (3D) or flat.
 * - Your area outlined, with a label showing its AQI and category word.
 * - Ground monitors as small pins with their latest PM2.5.
 * - 3D buildings when zoomed in (3D view only).
 */
export const STYLE_URL = "https://tiles.openfreemap.org/styles/positron";

maplibregl.setWorkerUrl(workerUrl);
const METRES_PER_AQI = 40;
const TILE_OPACITY = 0.78;

export type MapMode = "flat" | "3d";

interface Props {
  data: AirMap;
  /** The point to mark: your exact position (you) or the chosen place. Drawn here only. */
  here: { lat: number; lon: number; you: boolean; name: string } | null;
  hour: number;
  mode: MapMode;
  label: string;
  onUnavailable: (reason: "webgl" | "tiles") => void;
}

/** A design token's value (maps take plain colour strings, not CSS variables). */
function token(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(`--color-${name}`).trim();
}

function cssColour(category: Category | null | undefined): string {
  return token(category ? `aqi-${category.replace("_", "-")}` : "border-strong");
}

function hasWebGl(): boolean {
  try {
    const canvas = document.createElement("canvas");
    return Boolean(canvas.getContext("webgl2") ?? canvas.getContext("webgl"));
  } catch {
    return false;
  }
}

function reducedMotion(): boolean {
  return window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
}

function cellFeatures(data: AirMap, hour: number, mode: MapMode) {
  return {
    type: "FeatureCollection" as const,
    features: data.cells.map((cell, i) => {
      const [south, west, north, east] = cell.bounds;
      const aqi = cell.aqi[hour] ?? null;
      return {
        type: "Feature" as const,
        properties: {
          colour: cssColour(cell.category[hour]),
          height: mode === "3d" && aqi !== null ? aqi * METRES_PER_AQI : 0,
          centre: i === data.center_index,
        },
        geometry: {
          type: "Polygon" as const,
          coordinates: [
            [
              [west, south],
              [east, south],
              [east, north],
              [west, north],
              [west, south],
            ],
          ],
        },
      };
    }),
  };
}

function blockBounds(data: AirMap): [[number, number], [number, number]] {
  const souths = data.cells.map((c) => c.bounds[0]);
  const wests = data.cells.map((c) => c.bounds[1]);
  const norths = data.cells.map((c) => c.bounds[2]);
  const easts = data.cells.map((c) => c.bounds[3]);
  return [
    [Math.min(...wests), Math.min(...souths)],
    [Math.max(...easts), Math.max(...norths)],
  ];
}

const VIEW = {
  flat: { pitch: 0, bearing: 0 },
  "3d": { pitch: 52, bearing: -18 },
} as const;

export default function AirMapView({ data, here, hour, mode, label, onUnavailable }: Props) {
  const { t, i18n } = useTranslation();
  const container = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const centreLabel = useRef<HTMLDivElement | null>(null);
  const ready = useRef(false);
  const draw = useRef<() => void>(() => {});
  const latest = useRef({ data, hour, mode, t, here });
  // Keep the newest props for the map's own callbacks (runs before the effects below).
  useEffect(() => {
    latest.current = { data, hour, mode, t, here };
  });

  // Create the map once per place.
  useEffect(() => {
    const element = container.current;
    if (!element) return;
    if (!hasWebGl()) {
      onUnavailable("webgl");
      return;
    }
    const start = latest.current;
    const centre = start.data.cells[start.data.center_index];
    const tr = latest.current.t;
    const map = new maplibregl.Map({
      container: element,
      style: STYLE_URL,
      // The map's own buttons and hints, in the page's language.
      locale: {
        "NavigationControl.ZoomIn": tr("airMap.mapZoomIn"),
        "NavigationControl.ZoomOut": tr("airMap.mapZoomOut"),
        "NavigationControl.ResetBearing": tr("airMap.mapResetNorth"),
        "AttributionControl.ToggleAttribution": tr("airMap.mapCredits"),
        "CooperativeGesturesHandler.WindowsHelpText": tr("airMap.mapCtrlHint"),
        "CooperativeGesturesHandler.MacHelpText": tr("airMap.mapMacHint"),
        "CooperativeGesturesHandler.MobileHelpText": tr("airMap.mapTouchHint"),
        "Map.Title": tr("airMap.mapTitle"),
      },
      center: centre ? [centre.lon, centre.lat] : [77.2, 28.6],
      zoom: 8.6,
      minZoom: 6,
      maxZoom: 16,
      ...VIEW[start.mode],
      cooperativeGestures: true, // the page scrolls normally; ctrl/two fingers zoom the map
      attributionControl: { compact: true },
    });
    mapRef.current = map;
    map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), "top-right");

    // Only failures that leave no map are fatal (the style or the 3D context), not a single
    // missing tile, font or icon.
    map.on("error", (event) => {
      const sourceId = (event as { sourceId?: string }).sourceId;
      if (!ready.current && !sourceId) onUnavailable("tiles");
    });
    map.on("webglcontextlost", () => onUnavailable("webgl"));

    map.on("load", () => {
      ready.current = true;
      const { data: d, hour: h, mode: m, t: tl0 } = latest.current;
      // Our layers go under the place names, so labels stay readable on top.
      const firstLabel = map.getStyle().layers?.find((layer) => layer.type === "symbol")?.id;
      map.addSource("air", { type: "geojson", data: cellFeatures(d, h, m) });
      map.addLayer(
        {
          id: "air-tiles",
          type: "fill-extrusion",
          source: "air",
          paint: {
            "fill-extrusion-color": ["get", "colour"],
            "fill-extrusion-height": ["get", "height"],
            "fill-extrusion-base": 0,
            "fill-extrusion-opacity": TILE_OPACITY,
          },
        },
        firstLabel,
      );
      map.addLayer(
        {
          id: "air-grid",
          type: "line",
          source: "air",
          paint: { "line-color": token("canvas"), "line-width": 1, "line-opacity": 0.9 },
        },
        firstLabel,
      );
      map.addLayer({
        id: "air-centre",
        type: "line",
        source: "air",
        filter: ["==", ["get", "centre"], true],
        paint: { "line-color": token("ink"), "line-width": 3 },
      });
      if (map.getSource("openmaptiles")) {
        map.addLayer(
          {
            id: "buildings-3d",
            type: "fill-extrusion",
            source: "openmaptiles",
            "source-layer": "building",
            minzoom: 13,
            layout: { visibility: m === "3d" ? "visible" : "none" },
            paint: {
              "fill-extrusion-color": token("hairline"),
              "fill-extrusion-height": ["coalesce", ["get", "render_height"], 6],
              "fill-extrusion-base": ["coalesce", ["get", "render_min_height"], 0],
              "fill-extrusion-opacity": 0.85,
            },
          },
          firstLabel,
        );
      }

      // Your area: AQI number and category word, always readable.
      // Your area: a callout above its point (AQI number + category word), never covered
      // by the monitor dots, which are small and numbered like the list below the map.
      const here = document.createElement("div");
      here.setAttribute("aria-hidden", "true");
      here.className =
        "pointer-events-none z-10 whitespace-nowrap rounded-full border border-ink bg-canvas px-3 py-1 text-caption text-ink shadow-float";
      centreLabel.current = here;
      if (centre) {
        // Above the square's north edge (clear of the town name at its centre); below its south
        // edge when a "You are here" pin is shown, so the two labels never collide.
        const below = latest.current.here !== null;
        new maplibregl.Marker({
          element: here,
          anchor: below ? "top" : "bottom",
          offset: [0, below ? 4 : -4],
        })
          .setLngLat([centre.lon, below ? centre.bounds[0] : centre.bounds[2]])
          .addTo(map);
        const dot = document.createElement("div");
        dot.setAttribute("aria-hidden", "true");
        dot.className = "pointer-events-none size-3 rounded-full border-2 border-canvas bg-ink";
        new maplibregl.Marker({ element: dot }).setLngLat([centre.lon, centre.lat]).addTo(map);
      }

      d.stations.forEach((station, i) => {
        const pin = document.createElement("div");
        pin.setAttribute("aria-hidden", "true");
        pin.className =
          "pointer-events-none flex size-6 items-center justify-center rounded-full border-2 border-canvas bg-ink text-caption-sm text-canvas shadow-float";
        pin.textContent = String(i + 1);
        // Anchored at their corner, so a monitor next to your area doesn't hide its dot.
        new maplibregl.Marker({ element: pin, anchor: "bottom-left", offset: [3, -3] })
          .setLngLat([station.lon, station.lat])
          .addTo(map);
      });

      // You are here: a pin at your exact position (on top of everything else).
      const you = latest.current.here;
      if (you) {
        const pin = document.createElement("div");
        pin.setAttribute("aria-hidden", "true");
        pin.className = "pointer-events-none z-20 flex flex-col items-center";
        const label = document.createElement("span");
        label.className =
          "mb-1 whitespace-nowrap rounded-full bg-primary-active px-2 py-0.5 text-caption-sm text-on-primary shadow-float";
        label.textContent = you.you ? tl0("airMap.youAreHere") : you.name;
        const dot = document.createElement("span");
        dot.className =
          "size-4 rounded-full border-[3px] border-canvas bg-primary-active shadow-float ring-1 ring-primary-active";
        pin.append(label, dot);
        new maplibregl.Marker({ element: pin, anchor: "bottom" })
          .setLngLat([you.lon, you.lat])
          .addTo(map);
      }
      const bounds = blockBounds(d);
      if (you) {
        bounds[0] = [Math.min(bounds[0][0], you.lon), Math.min(bounds[0][1], you.lat)];
        bounds[1] = [Math.max(bounds[1][0], you.lon), Math.max(bounds[1][1], you.lat)];
      }
      map.fitBounds(bounds, { padding: 32, duration: 0, ...VIEW[m] });
      // Credits start folded into their (i) button, so they don't cover the map on phones.
      element
        .querySelector(".maplibregl-compact-show")
        ?.classList.remove("maplibregl-compact-show");
      drawHour();
    });

    function drawHour() {
      const { data: d, hour: h, mode: m, t: tl } = latest.current;
      const source = map.getSource("air") as maplibregl.GeoJSONSource | undefined;
      source?.setData(cellFeatures(d, h, m));
      const cell = d.cells[d.center_index];
      const aqi = cell?.aqi[h];
      const category = cell?.category[h];
      if (centreLabel.current) {
        centreLabel.current.textContent =
          aqi != null && category
            ? tl("airMap.hereLabel", {
                aqi: formatNumber(aqi),
                category: tl(`aqi.category.${category}`),
              })
            : tl("airMap.here");
      }
    }
    draw.current = drawHour;

    return () => {
      ready.current = false;
      mapRef.current = null;
      map.remove();
    };
    // Rebuilt only for a new place or language; hour and view changes update it in place.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data.center_cell, i18n.language, here?.lat, here?.lon]);

  // A new hour or a new view: recolour / re-raise the tiles, tilt the camera.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready.current) return;
    draw.current();
    if (map.getLayer("buildings-3d")) {
      map.setLayoutProperty("buildings-3d", "visibility", mode === "3d" ? "visible" : "none");
    }
    map.easeTo({ ...VIEW[mode], duration: reducedMotion() ? 0 : 600 });
  }, [hour, mode, data, t]);

  return (
    <div
      ref={container}
      // A labelled group, not an image: the map has its own buttons (zoom, compass, credits).
      role="group"
      aria-label={label}
      className="h-80 w-full overflow-hidden rounded-md bg-surface-soft tablet:h-[26rem]"
    />
  );
}
