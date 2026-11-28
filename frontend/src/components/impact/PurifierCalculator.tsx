import { useQuery } from "@tanstack/react-query";
import { useId, useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { api } from "../../lib/api";
import { formatNumber } from "../../lib/format";
import { Button } from "../ui/Button";
import { ChoiceChips } from "../ui/ChoiceChips";
import { ErrorState } from "../ui/ErrorState";
import { TextInput } from "../ui/TextInput";

type Preset = "small" | "medium" | "large" | "custom";

// Preset inputs only; the maths runs on the backend (GET /purifier).
const ROOM_M2: Record<Exclude<Preset, "custom">, number> = { small: 10, medium: 15, large: 25 };
const CADR_M3H: Record<Exclude<Preset, "custom">, number> = { small: 150, medium: 250, large: 400 };

const LABELS = {
  room: { small: "purifier.roomSmall", medium: "purifier.roomMedium", large: "purifier.roomLarge" },
  cadr: { small: "purifier.cadrSmall", medium: "purifier.cadrMedium", large: "purifier.cadrLarge" },
} as const;

/** Accepts Latin and Devanagari digits and a decimal point. */
function parseNumber(text: string): number | null {
  const ascii = text.trim().replace(/[०-९]/g, (d) => String(d.charCodeAt(0) - 0x0966));
  if (!/^\d+(\.\d+)?$/.test(ascii)) return null;
  return Number(ascii);
}

/** Public calculator: how long a purifier takes to clean a room. Nothing is saved. */
export function PurifierCalculator() {
  const { t } = useTranslation();
  const titleId = useId();
  const [room, setRoom] = useState<Preset>("medium");
  const [cadr, setCadr] = useState<Preset>("medium");
  const [roomText, setRoomText] = useState("");
  const [cadrText, setCadrText] = useState("");
  const [touched, setTouched] = useState(false);
  const [asked, setAsked] = useState<{ room: number; cadr: number } | null>(null);
  const roomRef = useRef<HTMLInputElement>(null);
  const cadrRef = useRef<HTMLInputElement>(null);

  const roomValue = room === "custom" ? parseNumber(roomText) : ROOM_M2[room];
  const cadrValue = cadr === "custom" ? parseNumber(cadrText) : CADR_M3H[cadr];
  const roomValid = roomValue !== null && roomValue >= 3 && roomValue <= 200;
  const cadrValid = cadrValue !== null && cadrValue >= 10 && cadrValue <= 3000;

  const result = useQuery({
    queryKey: ["purifier", asked?.room, asked?.cadr],
    queryFn: ({ signal }) => api.purifier(asked?.room ?? 0, asked?.cadr ?? 0, signal),
    enabled: asked !== null,
    staleTime: Infinity,
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    setTouched(true);
    if (!roomValid) {
      roomRef.current?.focus();
      return;
    }
    if (!cadrValid) {
      cadrRef.current?.focus();
      return;
    }
    setAsked({ room: roomValue, cadr: cadrValue });
  };

  const presets = (prefix: "room" | "cadr") =>
    (["small", "medium", "large", "custom"] as const).map((value) => ({
      value,
      label: value === "custom" ? t("purifier.custom") : t(LABELS[prefix][value]),
    }));

  return (
    <section aria-labelledby={titleId} className="rounded-md border border-hairline p-6 tablet:p-8">
      <h2 id={titleId} className="text-display-sm text-ink">
        {t("purifier.title")}
      </h2>
      <p className="mt-2 max-w-[70ch] text-body-md text-body">{t("purifier.body")}</p>
      <form noValidate onSubmit={submit} className="mt-6 flex flex-col gap-6">
        <ChoiceChips<Preset>
          legend={t("purifier.roomLegend")}
          options={presets("room")}
          value={room}
          onChange={(value) => {
            setRoom(value);
            setAsked(null);
            setTouched(false);
          }}
        />
        {room === "custom" ? (
          <TextInput
            ref={roomRef}
            label={t("purifier.roomCustom")}
            inputMode="decimal"
            className="max-w-80"
            value={roomText}
            onChange={(event) => {
              setRoomText(event.target.value);
              setAsked(null);
            }}
            error={touched && !roomValid ? t("purifier.roomInvalid") : null}
          />
        ) : null}
        <ChoiceChips<Preset>
          legend={t("purifier.cadrLegend")}
          options={presets("cadr")}
          value={cadr}
          onChange={(value) => {
            setCadr(value);
            setAsked(null);
            setTouched(false);
          }}
        />
        {cadr === "custom" ? (
          <TextInput
            ref={cadrRef}
            label={t("purifier.cadrCustom")}
            hint={t("purifier.cadrHint")}
            inputMode="decimal"
            className="max-w-80"
            value={cadrText}
            onChange={(event) => {
              setCadrText(event.target.value);
              setAsked(null);
            }}
            error={touched && !cadrValid ? t("purifier.cadrInvalid") : null}
          />
        ) : null}
        <div>
          <Button type="submit" variant="secondary" loading={result.isFetching}>
            {t("purifier.submit")}
          </Button>
        </div>
      </form>
      {/* Errors announce themselves (role="alert"); only results go through the live region. */}
      {result.isError ? (
        <div className="mt-6">
          <ErrorState error={result.error} onRetry={() => void result.refetch()} />
        </div>
      ) : null}
      <div aria-live="polite" className="mt-6">
        {!result.isError && result.data ? (
          <div className="rounded-md bg-surface-soft p-6">
            <p className="text-title-md text-ink">
              {t("purifier.result", { minutes: formatNumber(result.data.minutes_to_clean) })}
            </p>
            <p className="mt-2 text-body-md text-body">
              {t(`purifier.rating_${result.data.rating}`)} ·{" "}
              {t("purifier.ach", { ach: formatNumber(result.data.air_changes_per_hour, 1) })}
            </p>
            <p className="mt-2 text-caption-sm text-muted">{t("purifier.note")}</p>
          </div>
        ) : null}
      </div>
    </section>
  );
}
