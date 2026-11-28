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
import { TextInput } from "../components/ui/TextInput";
import { ApiError, type Me } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useDeleteAccount, useGiveConsent, useMe, useUpdateSettings } from "../lib/family";
import { formatLongDate } from "../lib/format";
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
          <PrivacySection me={me.data} />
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
