import { useQueryClient } from "@tanstack/react-query";
import { useId, useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router";

import { LocationSearchPill } from "../components/air/LocationSearchPill";
import { SetupCard } from "../components/family/SetupCard";
import { LanguageSelector } from "../components/layout/LanguageSelector";
import { Button } from "../components/ui/Button";
import { ActionRow, Dialog } from "../components/ui/Dialog";
import { ErrorState } from "../components/ui/ErrorState";
import { PageContainer } from "../components/ui/PageContainer";
import { PageSkeleton } from "../components/ui/PageSkeleton";
import { PrivacyContact } from "../components/ui/PrivacyContact";
import { SignInPrompt } from "../components/ui/SignInPrompt";
import { Switch } from "../components/ui/Switch";
import { TextInput } from "../components/ui/TextInput";
import { ApiError, type Me } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useDeleteAccount, useGiveConsent, useMe, useUpdateSettings } from "../lib/family";
import { formatLongDate, formatNumber } from "../lib/format";
import { DEFAULT_LOCATION, homeChoice, storedLabel, type LocationChoice } from "../lib/location";
import { useDocumentTitle } from "../lib/useDocumentTitle";
import { usePlaceName } from "../lib/usePlaceName";

function errorText(error: unknown, t: ReturnType<typeof useTranslation>["t"]) {
  return t(`errors.${error instanceof ApiError ? error.code : "generic"}`);
}

function Section({
  id,
  title,
  children,
}: {
  id: string;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section aria-labelledby={id} className="py-8 first:pt-0">
      <h2 id={id} className="text-title-md text-ink">
        {title}
      </h2>
      {children}
    </section>
  );
}

export default function Settings() {
  const { t } = useTranslation();
  useDocumentTitle(t("settings.pageTitle"));
  const { status } = useAuth();

  return (
    <PageContainer title={t("settings.title")} width="reading">
      <div className="flex flex-col divide-y divide-hairline-soft">
        <Section id="settings-language" title={t("settings.languageTitle")}>
          <p className="mt-1 text-body-sm text-muted">{t("settings.languageBody")}</p>
          <div className="mt-4">
            <LanguageSelector />
          </div>
        </Section>
        {status === "signedIn" ? (
          <SignedInSettings />
        ) : (
          <Section id="settings-account" title={t("settings.accountTitle")}>
            <div className="mt-4">
              {status === "loading" ? (
                <PageSkeleton />
              ) : (
                <SignInPrompt message={t("signInPrompt.settings")} headingLevel={3} />
              )}
            </div>
          </Section>
        )}
      </div>
    </PageContainer>
  );
}

function SignedInSettings() {
  const { t } = useTranslation();
  const me = useMe();
  if (me.isPending) {
    return (
      <div
        aria-hidden="true"
        className="my-8 h-64 rounded-md bg-surface-soft motion-safe:animate-pulse"
      />
    );
  }
  if (me.isError) {
    return (
      <div className="py-8">
        <ErrorState error={me.error} onRetry={() => void me.refetch()} />
      </div>
    );
  }
  const consented = Boolean(me.data.consent?.is_current);
  return (
    <>
      {consented ? (
        <>
          <HomeSection me={me.data} />
          <PurifierSection me={me.data} />
          <PrivacySection me={me.data} />
          <AiSection me={me.data} />
        </>
      ) : (
        <div className="py-8">
          <p className="mb-4 text-body-sm text-muted">{t("settings.setupFirst")}</p>
          <SetupCard me={me.data} />
        </div>
      )}
      <AccountSection />
      <DeleteSection />
    </>
  );
}

function HomeSection({ me }: { me: Me }) {
  const { t } = useTranslation();
  const update = useUpdateSettings();
  const [choice, setChoice] = useState<LocationChoice | null>(null);
  const [saved, setSaved] = useState(false);
  const current = me.home ? homeChoice(me.home) : null;
  const shown = choice ?? current;
  const currentName = usePlaceName(current ?? DEFAULT_LOCATION);
  const choiceName = usePlaceName(choice ?? DEFAULT_LOCATION);

  const save = () => {
    if (!choice) return;
    update.mutate(
      { home: { label: storedLabel(choice), lat: choice.lat, lon: choice.lon } },
      {
        onSuccess: () => {
          setChoice(null);
          setSaved(true);
        },
      },
    );
  };

  return (
    <Section id="settings-home" title={t("settings.homeTitle")}>
      <p className="mt-1 text-body-sm text-muted">{t("settings.homeBody")}</p>
      <p className="mt-4 text-body-md text-ink">
        {current ? t("settings.homeCurrent", { place: currentName }) : t("settings.homeNone")}
      </p>
      <div className="mt-4">
        <LocationSearchPill
          location={shown ?? DEFAULT_LOCATION}
          showCurrent={shown !== null}
          submitLabel={t("location.searchSubmit")}
          onLocationChange={(next) => {
            setChoice(next);
            setSaved(false);
          }}
        />
      </div>
      {choice ? (
        <div className="mt-2 flex flex-col gap-3 tablet:flex-row tablet:items-center">
          <p className="text-body-md text-ink">
            {t("onboarding.homeSelected", { place: choiceName })}
          </p>
          <Button
            size="sm"
            onClick={save}
            loading={update.isPending}
            loadingLabel={t("common.saving")}
          >
            {t("settings.homeSave")}
          </Button>
        </div>
      ) : null}
      <p role="status" className="mt-2 text-body-sm text-muted">
        {saved ? t("settings.homeSaved") : ""}
      </p>
      {update.isError ? (
        <p role="alert" className="mt-2 text-body-sm text-error">
          {errorText(update.error, t)}
        </p>
      ) : null}
    </Section>
  );
}

function PrivacySection({ me }: { me: Me }) {
  const { t } = useTranslation();
  const labelId = useId();
  const storedId = useId();
  const consent = useGiveConsent();
  const [confirmOff, setConfirmOff] = useState(false);
  const [message, setMessage] = useState("");
  const health = me.consent?.health ?? false;

  const setHealth = (value: boolean) =>
    consent.mutate(value, {
      onSuccess: () => {
        setConfirmOff(false);
        setMessage(value ? t("settings.healthOnSaved") : t("settings.healthOffSaved"));
      },
    });

  return (
    <Section id="settings-privacy" title={t("settings.privacyTitle")}>
      <p id={storedId} className="mt-1 text-body-sm text-body">
        {t("settings.privacyStored")}
      </p>
      <PrivacyContact className="mt-2 text-body-sm text-body" />
      {me.consent ? (
        <p className="mt-2 text-body-sm text-muted">
          {t("settings.consentGiven", { date: formatLongDate(new Date(me.consent.given_at)) })}
        </p>
      ) : null}
      <div className="mt-6 flex min-h-11 items-center gap-4">
        <button
          type="button"
          role="switch"
          aria-checked={health}
          aria-labelledby={labelId}
          aria-describedby={storedId}
          aria-busy={consent.isPending || undefined}
          onClick={() => {
            if (consent.isPending) return;
            if (health) setConfirmOff(true);
            else setHealth(true);
          }}
          className={`relative inline-flex h-8 w-14 shrink-0 items-center rounded-full border-2 transition-colors duration-150 ${
            health ? "border-ink bg-ink" : "border-muted-soft bg-canvas"
          }`}
        >
          <span
            aria-hidden="true"
            className={`size-5 rounded-full transition-transform duration-150 motion-reduce:transition-none ${
              health ? "translate-x-7 bg-canvas" : "translate-x-1 bg-muted-soft"
            }`}
          />
        </button>
        <span id={labelId} className="text-body-md text-ink">
          {t("settings.healthToggle")}
        </span>
      </div>
      <p role="status" className="mt-2 text-body-sm text-muted">
        {message}
      </p>
      {consent.isError && !confirmOff ? (
        <p role="alert" className="mt-2 text-body-sm text-error">
          {errorText(consent.error, t)}
        </p>
      ) : null}

      <Dialog
        open={confirmOff}
        title={t("settings.healthOffTitle")}
        description={t("settings.healthOffBody")}
        onClose={() => setConfirmOff(false)}
      >
        {consent.isError ? (
          <p role="alert" className="mb-4 text-body-sm text-error">
            {errorText(consent.error, t)}
          </p>
        ) : null}
        <ActionRow>
          <Button variant="danger" onClick={() => setHealth(false)} loading={consent.isPending}>
            {t("settings.healthOffConfirm")}
          </Button>
          <Button variant="secondary" data-autofocus onClick={() => setConfirmOff(false)}>
            {t("common.cancel")}
          </Button>
        </ActionRow>
      </Dialog>
    </Section>
  );
}

/** Parse a typed number (Devanagari digits allowed); NaN when it isn't one. */
function typedNumber(value: string): number {
  const text = value.trim().replace(/[०-९]/g, (d) => String(d.charCodeAt(0) - 0x966));
  return text === "" ? Number.NaN : Number(text);
}

function PurifierSection({ me }: { me: Me }) {
  const { t } = useTranslation();
  const update = useUpdateSettings();
  const [cadr, setCadr] = useState(me.purifier ? String(me.purifier.cadr_m3h) : "");
  const [room, setRoom] = useState(me.purifier ? String(me.purifier.room_m2) : "");
  const [touched, setTouched] = useState(false);
  const [message, setMessage] = useState("");
  const cadrRef = useRef<HTMLInputElement>(null);
  const roomRef = useRef<HTMLInputElement>(null);
  const cadrValue = typedNumber(cadr);
  const roomValue = typedNumber(room);
  const cadrOk = cadrValue >= 10 && cadrValue <= 3000;
  const roomOk = roomValue >= 3 && roomValue <= 200;

  const save = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setTouched(true);
    if (!cadrOk) return cadrRef.current?.focus();
    if (!roomOk) return roomRef.current?.focus();
    update.mutate(
      { purifier: { cadr_m3h: cadrValue, room_m2: roomValue } },
      { onSuccess: () => setMessage(t("settings.purifierSaved")) },
    );
  };
  const remove = () =>
    update.mutate(
      { purifier: null },
      {
        onSuccess: () => {
          setCadr("");
          setRoom("");
          setTouched(false);
          setMessage(t("settings.purifierRemoved"));
        },
      },
    );

  return (
    <Section id="settings-purifier" title={t("settings.purifierTitle")}>
      <p className="mt-1 text-body-sm text-muted">{t("settings.purifierBody")}</p>
      {me.purifier ? (
        <p className="mt-4 text-body-md text-ink">
          {t("settings.purifierCurrent", {
            cadr: formatNumber(me.purifier.cadr_m3h),
            room: formatNumber(me.purifier.room_m2, 1),
          })}
        </p>
      ) : null}
      <form noValidate onSubmit={save} className="mt-4 flex flex-col gap-4">
        <div className="grid grid-cols-1 gap-4 tablet:grid-cols-2">
          <TextInput
            ref={cadrRef}
            label={t("settings.purifierCadr")}
            value={cadr}
            inputMode="decimal"
            error={touched && !cadrOk ? t("settings.purifierCadrInvalid") : null}
            onChange={(event) => {
              setCadr(event.target.value);
              setMessage("");
            }}
          />
          <TextInput
            ref={roomRef}
            label={t("settings.purifierRoom")}
            value={room}
            inputMode="decimal"
            error={touched && !roomOk ? t("settings.purifierRoomInvalid") : null}
            onChange={(event) => {
              setRoom(event.target.value);
              setMessage("");
            }}
          />
        </div>
        <div className="flex flex-wrap gap-3">
          <Button
            type="submit"
            variant="secondary"
            size="sm"
            loading={update.isPending}
            loadingLabel={t("common.saving")}
          >
            {t("settings.purifierSave")}
          </Button>
          {me.purifier ? (
            <Button variant="secondary" size="sm" onClick={remove}>
              {t("settings.purifierRemove")}
            </Button>
          ) : null}
        </div>
      </form>
      <p role="status" className="mt-2 text-body-sm text-muted">
        {message}
      </p>
      {update.isError ? (
        <p role="alert" className="mt-2 text-body-sm text-error">
          {errorText(update.error, t)}
        </p>
      ) : null}
    </Section>
  );
}

function AiSection({ me }: { me: Me }) {
  const { t } = useTranslation();
  const bodyId = useId();
  const update = useUpdateSettings();
  const queryClient = useQueryClient();
  const [message, setMessage] = useState("");
  return (
    <Section id="settings-ai" title={t("settings.aiTitle")}>
      <p id={bodyId} className="mt-1 text-body-sm text-body">
        {t("settings.aiBody")}
      </p>
      <div className="mt-4">
        <Switch
          label={t("settings.aiToggle")}
          checked={me.ai_explanations}
          busy={update.isPending}
          describedBy={bodyId}
          onChange={(on) =>
            update.mutate(
              { aiExplanations: on },
              {
                onSuccess: () => {
                  queryClient.removeQueries({ queryKey: ["plan-story"] });
                  setMessage(on ? t("settings.aiOnSaved") : t("settings.aiOffSaved"));
                },
              },
            )
          }
        />
      </div>
      <p role="status" className="mt-2 text-body-sm text-muted">
        {message}
      </p>
      {update.isError ? (
        <p role="alert" className="mt-2 text-body-sm text-error">
          {errorText(update.error, t)}
        </p>
      ) : null}
    </Section>
  );
}

function AccountSection() {
  const { t } = useTranslation();
  const { session, signOut } = useAuth();
  const navigate = useNavigate();
  return (
    <Section id="settings-account" title={t("settings.accountTitle")}>
      {session?.user.email ? (
        <dl className="mt-4">
          <dt className="text-caption text-muted">{t("settings.email")}</dt>
          <dd className="break-all text-body-md text-ink">{session.user.email}</dd>
        </dl>
      ) : null}
      <Button
        variant="secondary"
        size="sm"
        className="mt-4"
        onClick={() => {
          void signOut().then(() => navigate("/", { replace: true }));
        }}
      >
        {t("account.signOut")}
      </Button>
    </Section>
  );
}

const CONFIRM_WORD = "DELETE";

function DeleteSection() {
  const { t } = useTranslation();
  const remove = useDeleteAccount();
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState("");
  const [mismatch, setMismatch] = useState(false);
  const [password, setPassword] = useState("");
  const [passwordMissing, setPasswordMissing] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const passwordRef = useRef<HTMLInputElement>(null);
  // Errors about the password belong to the password field, not the general alert.
  const passwordError =
    remove.error instanceof ApiError &&
    (remove.error.code === "wrong_password" || remove.error.code === "reauth_required")
      ? remove.error.code
      : null;

  const close = () => {
    // Don't keep the password in memory (state or the mutation's variables) once closed.
    setOpen(false);
    setPassword("");
    remove.reset();
  };

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (typed.trim().toUpperCase() !== CONFIRM_WORD) {
      setMismatch(true);
      inputRef.current?.focus();
      return;
    }
    if (!password) {
      setPasswordMissing(true);
      passwordRef.current?.focus();
      return;
    }
    remove.mutate(password, {
      onError: (error) => {
        if (
          error instanceof ApiError &&
          (error.code === "wrong_password" || error.code === "reauth_required")
        ) {
          passwordRef.current?.focus();
        }
      },
    });
  };

  return (
    <Section id="settings-delete" title={t("settings.deleteTitle")}>
      <p className="mt-1 text-body-sm text-body">{t("settings.deleteBody")}</p>
      <Button
        variant="dangerText"
        size="sm"
        className="mt-4 -ml-2"
        onClick={() => {
          setTyped("");
          setMismatch(false);
          setPassword("");
          setPasswordMissing(false);
          remove.reset();
          setOpen(true);
        }}
      >
        {t("settings.deleteButton")}
      </Button>

      <Dialog
        open={open}
        title={t("settings.deleteDialogTitle")}
        description={t("settings.deleteDialogBody")}
        onClose={close}
      >
        <form noValidate onSubmit={submit} className="flex flex-col gap-6">
          <TextInput
            ref={inputRef}
            data-autofocus
            label={t("settings.deleteConfirmLabel")}
            value={typed}
            autoComplete="off"
            autoCapitalize="characters"
            spellCheck={false}
            error={mismatch ? t("settings.deleteMismatch") : null}
            onChange={(event) => {
              setTyped(event.target.value);
              setMismatch(false);
            }}
          />
          <TextInput
            ref={passwordRef}
            type="password"
            label={t("settings.deletePasswordLabel")}
            hint={t("settings.deletePasswordHint")}
            value={password}
            autoComplete="current-password"
            error={
              passwordMissing
                ? t("settings.deletePasswordMissing")
                : passwordError
                  ? t(`errors.${passwordError}`)
                  : null
            }
            onChange={(event) => {
              setPassword(event.target.value);
              setPasswordMissing(false);
              if (passwordError) remove.reset();
            }}
          />
          {remove.isError && !passwordError ? (
            <p role="alert" className="text-body-sm text-error">
              {errorText(remove.error, t)}
            </p>
          ) : null}
          <ActionRow>
            <Button
              type="submit"
              variant="danger"
              loading={remove.isPending}
              loadingLabel={t("settings.deleting")}
            >
              {t("settings.deleteConfirm")}
            </Button>
            <Button variant="secondary" onClick={close}>
              {t("common.cancel")}
            </Button>
          </ActionRow>
        </form>
      </Dialog>
    </Section>
  );
}
