import { Plus, Trash2 } from "lucide-react";
import { useId, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import type { Effort, RoutineItem, RoutineKind } from "../../lib/api";
import { formatClockHour } from "../../lib/format";
import { Button } from "../ui/Button";
import { SelectField } from "../ui/SelectField";

export const ROUTINE_KINDS: RoutineKind[] = [
  "walk",
  "school",
  "office",
  "travel_out",
  "travel_back",
  "play",
  "exercise",
];
export const EFFORTS: Effort[] = ["light", "moderate", "hard"];
const LENGTHS = [15, 30, 45, 60, 90, 120, 180, 240, 300, 360, 420, 480, 540, 600];
export const MAX_ROUTINE = 6;

/** Sensible first guesses, so adding a part of the day takes one tap. */
const DEFAULTS: Record<RoutineKind, Omit<RoutineItem, "kind">> = {
  walk: { start_hour: 6, minutes: 45, effort: "moderate" },
  school: { start_hour: 8, minutes: 360, effort: "light" },
  office: { start_hour: 9, minutes: 480, effort: "light" },
  travel_out: { start_hour: 8, minutes: 45, effort: "light" },
  travel_back: { start_hour: 18, minutes: 45, effort: "light" },
  play: { start_hour: 17, minutes: 60, effort: "hard" },
  exercise: { start_hour: 7, minutes: 45, effort: "hard" },
};

export function useDurationLabel() {
  const { t } = useTranslation();
  return (minutes: number) => {
    const h = Math.floor(minutes / 60);
    const m = minutes % 60;
    if (h === 0) return t("duration.minutes", { m });
    if (m === 0) return t("duration.hours", { count: h });
    return t("duration.hoursMinutes", { count: h, m });
  };
}

interface Props {
  value: RoutineItem[];
  onChange: (value: RoutineItem[]) => void;
}

/** Up to 6 parts of a usual day: what, when it usually starts (whole hours), how long, how hard. */
let keySeed = 0;
const newKey = () => ++keySeed;

export function RoutineEditor({ value, onChange }: Props) {
  const { t } = useTranslation();
  const hintId = useId();
  const addId = useId();
  const duration = useDurationLabel();
  // Stable keys, so removing one part never hands its focus or fields to the next one.
  const [keys, setKeys] = useState<number[]>(() => value.map(() => newKey()));
  const rowKeys = keys.length === value.length ? keys : value.map((_, i) => keys[i] ?? -1 - i);
  const firstSelects = useRef(new Map<number, HTMLSelectElement>());
  // Move focus once React has drawn the change (the target may be new or just re-shown).
  const focusSoon = (target: number | "add") =>
    window.setTimeout(() => {
      if (target === "add") document.getElementById(addId)?.focus();
      else firstSelects.current.get(target)?.focus();
    }, 0);

  const update = (index: number, patch: Partial<RoutineItem>) =>
    onChange(value.map((item, i) => (i === index ? { ...item, ...patch } : item)));
  const add = () => {
    const used = new Set(value.map((i) => i.kind));
    const kind = ROUTINE_KINDS.find((k) => !used.has(k)) ?? "walk";
    const key = newKey();
    setKeys([...rowKeys, key]);
    onChange([...value, { kind, ...DEFAULTS[kind] }]);
    focusSoon(key); // straight to the new part's first question
  };
  const remove = (index: number) => {
    const left = rowKeys.filter((_, i) => i !== index);
    setKeys(left);
    onChange(value.filter((_, i) => i !== index));
    focusSoon(left[index] ?? left[index - 1] ?? "add");
  };
  const lengths = (current: number) =>
    (LENGTHS.includes(current) ? LENGTHS : [...LENGTHS, current].sort((a, b) => a - b)).map(
      (m) => ({ value: String(m), label: duration(m) }),
    );

  return (
    <fieldset aria-describedby={hintId} className="flex flex-col gap-4">
      <legend className="text-caption text-ink">{t("memberForm.routineTitle")}</legend>
      <p id={hintId} className="-mt-2 text-body-sm text-muted">
        {t("memberForm.routineHint")}
      </p>
      {value.length ? (
        <ol className="flex flex-col gap-4">
          {value.map((item, index) => {
            const key = rowKeys[index] ?? index;
            const what = t(`routine.kind.${item.kind}`);
            return (
              <li key={key} className="rounded-md border border-hairline p-4">
                <fieldset>
                  <legend className="text-caption text-muted">
                    {t("memberForm.routineItem", { n: index + 1, what })}
                  </legend>
                  <div className="mt-3 grid grid-cols-1 gap-4 tablet:grid-cols-2">
                    <SelectField<RoutineKind>
                      ref={(el) => {
                        if (el) firstSelects.current.set(key, el);
                        else firstSelects.current.delete(key);
                      }}
                      label={t("memberForm.routineKind")}
                      value={item.kind}
                      options={ROUTINE_KINDS.map((k) => ({
                        value: k,
                        label: t(`routine.kind.${k}`),
                      }))}
                      onChange={(kind) => update(index, { kind })}
                    />
                    <SelectField
                      label={t("memberForm.routineStart")}
                      value={String(item.start_hour)}
                      options={Array.from({ length: 24 }, (_, h) => ({
                        value: String(h),
                        label: formatClockHour(h),
                      }))}
                      onChange={(hour) => update(index, { start_hour: Number(hour) })}
                    />
                    <SelectField
                      label={t("memberForm.routineLength")}
                      value={String(item.minutes)}
                      options={lengths(item.minutes)}
                      onChange={(minutes) => update(index, { minutes: Number(minutes) })}
                    />
                    <SelectField<Effort>
                      label={t("memberForm.routineEffort")}
                      value={item.effort ?? "moderate"}
                      options={EFFORTS.map((e) => ({ value: e, label: t(`routine.effort.${e}`) }))}
                      onChange={(effort) => update(index, { effort })}
                    />
                  </div>
                  <Button
                    variant="secondary"
                    size="sm"
                    className="mt-4"
                    aria-label={t("memberForm.routineRemove", {
                      what,
                      time: formatClockHour(item.start_hour),
                    })}
                    icon={<Trash2 aria-hidden="true" className="size-4" strokeWidth={1.75} />}
                    onClick={() => remove(index)}
                  >
                    {t("family.remove")}
                  </Button>
                </fieldset>
              </li>
            );
          })}
        </ol>
      ) : null}
      {value.length < MAX_ROUTINE ? (
        <Button
          id={addId}
          variant="secondary"
          size="sm"
          className="self-start"
          icon={<Plus aria-hidden="true" className="size-4" strokeWidth={1.75} />}
          onClick={add}
        >
          {t("memberForm.routineAdd")}
        </Button>
      ) : (
        <p className="text-body-sm text-muted">{t("memberForm.routineMax")}</p>
      )}
    </fieldset>
  );
}
