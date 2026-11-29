import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { AdviceCard } from "../components/air/AdviceCard";
import { AirMapCard } from "../components/air/AirMapCard";
import { AqiHeroCard } from "../components/air/AqiHeroCard";
import { ForecastSection } from "../components/air/ForecastSection";
import { LocationSearchPill, type Day } from "../components/air/LocationSearchPill";
import { PollutantGrid } from "../components/air/PollutantGrid";
import { WeatherStrip } from "../components/air/WeatherStrip";
import { SetupCard } from "../components/family/SetupCard";
import { FamilyToday } from "../components/plan/FamilyToday";
import { ButtonLink } from "../components/ui/Button";
import { ErrorState } from "../components/ui/ErrorState";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useMe } from "../lib/family";
import { formatLongDate, formatNumber } from "../lib/format";
import { homeChoice, useLocationChoice, type LocationChoice } from "../lib/location";
import { usePlaceName } from "../lib/usePlaceName";
import { useDocumentTitle } from "../lib/useDocumentTitle";

export function greetingKey(hour: number) {
  if (hour < 12) return "dashboard.greetingMorning" as const;
  if (hour < 17) return "dashboard.greetingAfternoon" as const;
  return "dashboard.greetingEvening" as const;
}

const FRESH_FOR = 10 * 60_000;

function Skeleton({ className }: { className: string }) {
  return (
    <div
      aria-hidden="true"
      className={`rounded-md bg-surface-soft motion-safe:animate-pulse ${className}`}
    />
  );
}

/**
 * Home page for everyone: live air for the chosen place. Signed-in users start at their saved
 * home area (a place picked here applies to this visit only), plus today's plan for each
 * family member.
 */
export default function Dashboard() {
  const { t } = useTranslation();
  useDocumentTitle(t("dashboard.pageTitle"));
  const { status } = useAuth();
  const { location: browserLocation, setLocation: setBrowserLocation } = useLocationChoice();
  const [day, setDay] = useState<Day>("today");
  const signedIn = status === "signedIn";
  const me = useMe();
  const [picked, setPicked] = useState<LocationChoice | null>(null);
  const home = signedIn ? me.data?.home : null;
  const location: LocationChoice = picked ?? (home ? homeChoice(home) : browserLocation);
  // Signed in: wait for the profile so the air for the home area is fetched once, not twice.
  const ready = !signedIn || !me.isPending;
  const setLocation = (next: LocationChoice) => {
    if (home) setPicked(next);
    else setBrowserLocation(next);
  };
  const key = [location.lat.toFixed(3), location.lon.toFixed(3)];

  const current = useQuery({
    queryKey: ["aqi-current", ...key],
    queryFn: ({ signal }) => api.current(location.lat, location.lon, signal),
    staleTime: FRESH_FOR,
    enabled: ready,
  });
  const forecast = useQuery({
    queryKey: ["aqi-forecast", ...key],
    queryFn: ({ signal }) => api.forecast(location.lat, location.lon, signal),
    staleTime: FRESH_FOR,
    enabled: ready,
  });

  const place = usePlaceName(location);
  const outlook = forecast.data?.days[day === "today" ? 0 : 1];
  const adviceCategory =
    day === "today" ? (current.data?.category ?? null) : (outlook?.max_category ?? null);
  const timeZone = forecast.data?.timezone ?? Intl.DateTimeFormat().resolvedOptions().timeZone;

  return (
    <div className="mx-auto w-full max-w-content px-4 py-10 tablet:px-6 desktop:px-10">
      {signedIn ? (
        <header className="mb-8">
          <h1 className="text-display-xl text-ink">{t(greetingKey(new Date().getHours()))}</h1>
          <p className="mt-1 text-body-md text-muted">{formatLongDate(new Date())}</p>
        </header>
      ) : (
        <header className="mb-8 flex flex-col gap-4 rounded-md bg-surface-soft p-6 tablet:flex-row tablet:items-center tablet:justify-between tablet:p-8">
          <div className="max-w-[60ch]">
            <h1 className="text-display-xl text-ink">{t("welcome.title")}</h1>
            <p className="mt-2 text-body-md text-body">{t("welcome.body")}</p>
          </div>
          <ButtonLink to="/login" wrap className="shrink-0">
            {t("welcome.cta")}
          </ButtonLink>
        </header>
      )}

      {signedIn && me.data && !me.data.onboarding_complete ? (
        <div className="mb-8">
          <SetupCard me={me.data} />
        </div>
      ) : null}

      <LocationSearchPill
        location={location}
        onLocationChange={setLocation}
        day={day}
        onDayChange={setDay}
      />
      {/* Announces the result (not just the place) once data for a new place is ready. */}
      <p className="sr-only" aria-live="polite">
        {current.isFetching
          ? t("common.loading")
          : current.data
            ? t("location.showingResult", {
                place,
                aqi: formatNumber(current.data.aqi),
                category: t(`aqi.category.${current.data.category}`),
              })
            : t("location.showing", { place })}
      </p>

      <div
        className={`mt-6 grid grid-cols-[minmax(0,1fr)] gap-6 ${
          forecast.isError ? "" : "desktop:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]"
        }`}
      >
        {current.isPending ? (
          <Skeleton className="h-[34rem] desktop:h-[30rem]" />
        ) : current.isError ? (
          <ErrorState error={current.error} onRetry={() => void current.refetch()} />
        ) : (
          <AqiHeroCard
            reading={current.data}
            place={place}
            hourNow={forecast.data?.hours[0]}
            timeZone={timeZone}
          />
        )}
        {forecast.isPending ? (
          <Skeleton className="h-[30rem]" />
        ) : forecast.isError ? null : (
          <AdviceCard
            day={day}
            outlook={outlook}
            category={adviceCategory}
            timeZone={timeZone}
            fetchedAt={forecast.data.fetched_at}
          />
        )}
      </div>

      <div className="mt-section flex flex-col gap-section">
        {signedIn && me.data ? <FamilyToday me={me.data} day={day} /> : null}
        {forecast.isPending ? (
          <Skeleton className="h-[28rem]" />
        ) : forecast.isError ? (
          <ErrorState error={forecast.error} onRetry={() => void forecast.refetch()} />
        ) : (
          <ForecastSection forecast={forecast.data} day={day} />
        )}
        {/* Below the plans and forecast: the map is extra detail, and heavy on slow phones. */}
        {ready ? (
          <AirMapCard
            location={location}
            place={place}
            // The exact point this browser knows (GPS or a searched place); a saved home is
            // only an ~11 km area, so there is no exact point for it.
            exact={picked ?? (home ? null : browserLocation)}
          />
        ) : null}
        {current.data ? (
          <>
            <PollutantGrid
              pollutants={current.data.pollutants}
              dominant={current.data.dominant_pollutant}
            />
            <WeatherStrip weather={current.data.weather} />
          </>
        ) : null}
      </div>
    </div>
  );
}
