import { Lock } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import {
  ApiError,
  type AgeBand,
  type CommuteMode,
  type Condition,
  type MaskType,
  type Member,
  type MemberIn,
  type RoutineItem,
} from "../../lib/api";
import { useSaveMember } from "../../lib/family";
import { Button } from "../ui/Button";
import { CheckboxField } from "../ui/CheckboxField";
import { ChoiceChips } from "../ui/ChoiceChips";
import { ActionRow } from "../ui/Dialog";
import { TextInput } from "../ui/TextInput";
import { RoutineEditor } from "./RoutineEditor";

export const AGE_BANDS: AgeBand[] = ["0_5", "6_12", "13_17", "18_59", "60_plus"];
export const COMMUTES: CommuteMode[] = [
  "walk",
  "cycle",
  "bus",
  "metro",
  "car",
  "two_wheeler",
  "none",
];
export const MASKS: MaskType[] = ["none", "cloth", "surgical", "n95"];
export const CONDITIONS: Condition[] = ["asthma", "copd", "heart", "pregnant", "allergies"];
const CHILD_BANDS: AgeBand[] = ["0_5", "6_12"];

/** Hindi keyboards often type Devanagari digits (३०); treat them like 30. */
export function toAsciiDigits(value: string): string {
  return value.replace(/[०-९]/g, (d) => String(d.charCodeAt(0) - 0x966));
}

interface Props {
  /** Member being edited, or null to add a new one. */
  member: Member | null;
  /** Whether the user agreed to store health conditions. */
  healthConsent: boolean;
  onSaved: (member: Member) => void;
  onCancel: () => void;
}

/** Add / edit one family member. Validation here is for guidance; the API enforces the rules. */
export function MemberForm({ member, healthConsent, onSaved, onCancel }: Props) {
  const { t } = useTranslation();
  const save = useSaveMember();
  const [nickname, setNickname] = useState(member?.nickname ?? "");
  const [ageBand, setAgeBand] = useState<AgeBand>(member?.age_band ?? "18_59");
  const [commute, setCommute] = useState<CommuteMode>(member?.commute_mode ?? "none");
  const [travel, setTravel] = useState(String(member?.commute_minutes ?? 0));
  const [minutes, setMinutes] = useState(String(member?.outdoor_minutes ?? 30));
  const [mask, setMask] = useState<MaskType>(member?.mask_type ?? "none");
  const [conditions, setConditions] = useState<Condition[]>(member?.conditions ?? []);
  const [routine, setRoutine] = useState<RoutineItem[]>(member?.routine ?? []);
  const [purifierRoom, setPurifierRoom] = useState(member?.sleeps_in_purifier_room ?? false);
  const [inhaler, setInhaler] = useState(member?.reliever_inhaler ?? false);
  const [breathless, setBreathless] = useState(member?.breathless_easily ?? false);
  const [touched, setTouched] = useState(false);
  const nicknameRef = useRef<HTMLInputElement>(null);
  const minutesRef = useRef<HTMLInputElement>(null);
  const travelRef = useRef<HTMLInputElement>(null);

  const isChild = CHILD_BANDS.includes(ageBand);
  const conditionOptions = CONDITIONS.filter((c) => !(c === "pregnant" && isChild));
  const minutesText = toAsciiDigits(minutes.trim());
  const minutesNumber = Number(minutesText);
  const minutesValid =
    minutesText !== "" &&
    Number.isInteger(minutesNumber) &&
    minutesNumber >= 0 &&
    minutesNumber <= 1440;
  const travelText = toAsciiDigits(travel.trim());
  const travelNumber = Number(travelText);
  const travelValid =
    travelText !== "" && Number.isInteger(travelNumber) && travelNumber >= 0 && travelNumber <= 600;
  const travelError = touched && !travelValid ? t("memberForm.commuteInvalid") : null;
  const nicknameError = touched && !nickname.trim() ? t("memberForm.nicknameRequired") : null;
  const minutesError = touched && !minutesValid ? t("memberForm.outdoorInvalid") : null;

  const onSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setTouched(true);
    // Move focus to the first problem so screen readers announce its error.
    if (!nickname.trim()) {
      nicknameRef.current?.focus();
      return;
    }
    if (!travelValid) {
      travelRef.current?.focus();
      return;
    }
    if (!minutesValid) {
      minutesRef.current?.focus();
      return;
    }
    const body: Omit<MemberIn, "reliever_inhaler" | "breathless_easily"> &
      Partial<Pick<MemberIn, "reliever_inhaler" | "breathless_easily">> = {
      nickname: nickname.trim(),
      age_band: ageBand,
      commute_mode: commute,
      commute_minutes: travelNumber,
      outdoor_minutes: minutesNumber,
      mask_type: mask,
      routine,
      sleeps_in_purifier_room: purifierRoom,
    };
    // Without health consent, health data is never sent (an edit leaves stored data alone).
    // Children can't be marked pregnant; that choice is dropped if the age group changed.
    if (healthConsent) {
      body.conditions = conditions.filter((c) => conditionOptions.includes(c));
      body.reliever_inhaler = inhaler;
      body.breathless_easily = breathless;
    }
    save.mutate({ id: member?.id ?? null, member: body as MemberIn }, { onSuccess: onSaved });
  };

  const error = save.error instanceof ApiError ? save.error.code : save.error ? "generic" : null;

  return (
    <form noValidate onSubmit={onSubmit} className="flex flex-col gap-6">
      <TextInput
        ref={nicknameRef}
        data-autofocus
        label={t("memberForm.nickname")}
        hint={t("memberForm.nicknameHint")}
        error={nicknameError}
        value={nickname}
        maxLength={30}
        autoComplete="off"
        required
        onChange={(event) => setNickname(event.target.value)}
      />
      <ChoiceChips
        legend={t("memberForm.ageBand")}
        options={AGE_BANDS.map((value) => ({ value, label: t(`ageBand.${value}`) }))}
        value={ageBand}
        onChange={setAgeBand}
      />
      <ChoiceChips
        legend={t("memberForm.commute")}
        options={COMMUTES.map((value) => ({ value, label: t(`commute.${value}`) }))}
        value={commute}
        onChange={setCommute}
      />
      <TextInput
        ref={travelRef}
        label={t("memberForm.commuteMinutes")}
        hint={t("memberForm.commuteHint")}
        error={travelError}
        value={travel}
        inputMode="numeric"
        type="text"
        pattern="[0-9०-९]*"
        className="max-w-80"
        onChange={(event) => setTravel(event.target.value)}
      />
      <TextInput
        ref={minutesRef}
        label={t("memberForm.outdoorMinutes")}
        hint={t("memberForm.outdoorHint")}
        error={minutesError}
        value={minutes}
        inputMode="numeric"
        type="text"
        pattern="[0-9०-९]*"
        className="max-w-80"
        onChange={(event) => setMinutes(event.target.value)}
      />
      <ChoiceChips
        legend={t("memberForm.mask")}
        hint={t("memberForm.maskHint")}
        options={MASKS.map((value) => ({ value, label: t(`mask.${value}`) }))}
        value={mask}
        onChange={setMask}
      />
      <RoutineEditor value={routine} onChange={setRoutine} />
      <CheckboxField
        label={t("memberForm.purifierRoom")}
        hint={t("memberForm.purifierRoomHint")}
        checked={purifierRoom}
        onChange={setPurifierRoom}
      />
      {healthConsent ? (
        <>
          <ChoiceChips<Condition>
            multiple
            legend={t("memberForm.conditions")}
            hint={t("memberForm.conditionsHint")}
            options={conditionOptions.map((value) => ({ value, label: t(`condition.${value}`) }))}
            value={conditions.filter((c) => conditionOptions.includes(c))}
            onChange={setConditions}
          />
          <fieldset className="flex flex-col gap-1" aria-describedby="health-answers-hint">
            <legend className="text-caption text-ink">{t("memberForm.healthAnswers")}</legend>
            <p id="health-answers-hint" className="mb-1 text-body-sm text-muted">
              {t("memberForm.healthAnswersHint")}
            </p>
            <CheckboxField
              label={t("memberForm.inhaler")}
              hint={inhaler && !conditions.length ? t("memberForm.inhalerNoCondition") : null}
              checked={inhaler}
              onChange={setInhaler}
            />
            <CheckboxField
              label={t("memberForm.breathless")}
              checked={breathless}
              onChange={setBreathless}
            />
          </fieldset>
        </>
      ) : (
        <p className="flex items-start gap-2 rounded-sm bg-surface-soft p-4 text-body-sm text-body">
          <Lock aria-hidden="true" className="mt-0.5 size-4 shrink-0" strokeWidth={1.75} />
          {t("memberForm.conditionsOff")}
        </p>
      )}

      {error ? (
        <p role="alert" className="text-body-sm text-error">
          {t(`errors.${error}`)}
        </p>
      ) : null}

      <ActionRow>
        <Button type="submit" loading={save.isPending} loadingLabel={t("common.saving")}>
          {t("common.save")}
        </Button>
        <Button variant="secondary" onClick={onCancel}>
          {t("common.cancel")}
        </Button>
      </ActionRow>
    </form>
  );
}
