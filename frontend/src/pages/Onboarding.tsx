import { useEffect, useId, useRef, useState, type ReactNode, type RefObject } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router";

import { LocationSearchPill } from "../components/air/LocationSearchPill";
import { FamilyManager } from "../components/family/FamilyManager";
import { SignedInOnly } from "../components/layout/SignedInOnly";
import { Button, ButtonLink } from "../components/ui/Button";
import { PrivacyContact } from "../components/ui/PrivacyContact";
import { ErrorState } from "../components/ui/ErrorState";
import { PageContainer } from "../components/ui/PageContainer";
import { PageSkeleton } from "../components/ui/PageSkeleton";
import { ApiError, type Me } from "../lib/api";
import { useGiveConsent, useMe, useMembers, useUpdateSettings } from "../lib/family";
import { homeChoice, readStoredLocation, storedLabel, type LocationChoice } from "../lib/location";
import { useDocumentTitle } from "../lib/useDocumentTitle";
import { usePlaceName } from "../lib/usePlaceName";

const TOTAL = 3;
type Step = 1 | 2 | 3;

function firstOpenStep(me: Me): Step {
  if (!me.consent?.is_current) return 1;
  if (!me.home) return 2;
  return 3;
}

function errorCode(error: unknown) {
  return error instanceof ApiError ? error.code : "generic";
}

/** First-time setup (optional; decision 2026-11-27): consent → home area → family members. */
export default function Onboarding() {
  const { t } = useTranslation();
  useDocumentTitle(t("onboarding.pageTitle"));
  return (
    <PageContainer title={t("onboarding.title")} width="reading">
      <SignedInOnly message={t("signInPrompt.family")}>
        <Steps />
      </SignedInOnly>
    </PageContainer>
  );
}

function Steps() {
  const { t } = useTranslation();
  const me = useMe();
  const [chosen, setStep] = useState<Step | null>(null);
  const step = chosen ?? (me.data ? firstOpenStep(me.data) : null);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const moved = useRef(false);

  // Move focus to the new step's heading (not on first render).
  useEffect(() => {
    if (step === null) return;
    if (moved.current) headingRef.current?.focus();
    moved.current = true;
  }, [step]);

  if (me.isError) return <ErrorState error={me.error} onRetry={() => void me.refetch()} />;
  if (!me.data || step === null) return <PageSkeleton />;

  return (
    <div>
      <div className="mb-8">
        <p className="text-body-sm text-muted">
          {t("onboarding.progress", { step, total: TOTAL })}
        </p>
        <div aria-hidden="true" className="mt-2 grid grid-cols-3 gap-2">
          {[1, 2, 3].map((n) => (
            <span key={n} className={`h-1 rounded-full ${n <= step ? "bg-ink" : "bg-hairline"}`} />
          ))}
        </div>
      </div>
      {step === 1 ? (
        <ConsentStep me={me.data} headingRef={headingRef} onDone={() => setStep(2)} />
      ) : step === 2 ? (
        <HomeStep
          me={me.data}
          headingRef={headingRef}
          onBack={() => setStep(1)}
          onDone={() => setStep(3)}
        />
      ) : (
        <MembersStep
          healthConsent={me.data.consent?.health ?? false}
          headingRef={headingRef}
          onBack={() => setStep(2)}
        />
      )}
    </div>
  );
}

interface StepProps {
  headingRef: RefObject<HTMLHeadingElement | null>;
}

function StepHeading({ headingRef, children }: StepProps & { children: string }) {
  return (
    <h2 ref={headingRef} tabIndex={-1} className="text-display-sm text-ink focus:outline-none">
      {children}
    </h2>
  );
}

/** Primary first in the DOM (and tab order); "Do this later" last. */
function StepActions({ children }: { children: ReactNode }) {
  const { t } = useTranslation();
  return (
    <div className="mt-8 flex flex-col gap-3 tablet:flex-row-reverse tablet:items-center tablet:justify-between">
      <div className="flex flex-col gap-3 tablet:flex-row-reverse">{children}</div>
      <ButtonLink to="/" variant="tertiary">
        {t("onboarding.later")}
      </ButtonLink>
    </div>
  );
}

function ConsentStep({ me, headingRef, onDone }: StepProps & { me: Me; onDone: () => void }) {
  const { t } = useTranslation();
  const consent = useGiveConsent();
  // Changed terms need a fresh, active "yes": boxes are only pre-ticked for the current version.
  const current = me.consent?.is_current ?? false;
  const [profile, setProfile] = useState(current);
  const [health, setHealth] = useState(current ? (me.consent?.health ?? false) : false);
  const [missing, setMissing] = useState(false);
  const profileRef = useRef<HTMLInputElement>(null);

  const submit = () => {
    if (!profile) {
      setMissing(true);
      profileRef.current?.focus();
      return;
    }
    consent.mutate(health, { onSuccess: onDone });
  };

  return (
    <section>
      <StepHeading headingRef={headingRef}>{t("onboarding.consentTitle")}</StepHeading>
      {me.consent && !me.consent.is_current ? (
        <p className="mt-3 rounded-sm bg-surface-soft p-4 text-body-sm text-body">
          {t("setup.reconsent")}
        </p>
      ) : null}
      <div className="mt-4 flex flex-col gap-3 text-body-md text-body">
        <p>{t("onboarding.consentWhat")}</p>
        <p>{t("onboarding.consentHealthWhat")}</p>
        <p>{t("onboarding.consentControl")}</p>
        <PrivacyContact />
      </div>
      <div className="mt-6 flex flex-col gap-4">
        <Checkbox
          inputRef={profileRef}
          checked={profile}
          onChange={(value) => {
            setProfile(value);
            if (value) setMissing(false);
          }}
          label={t("onboarding.consentProfile")}
          error={missing ? t("onboarding.consentNeeded") : null}
        />
        <Checkbox checked={health} onChange={setHealth} label={t("onboarding.consentHealth")} />
      </div>
      {consent.isError ? (
        <p role="alert" className="mt-4 text-body-sm text-error">
          {t(`errors.${errorCode(consent.error)}`)}
        </p>
      ) : null}
      <StepActions>
        <Button onClick={submit} loading={consent.isPending} loadingLabel={t("common.saving")}>
          {t("common.continue")}
        </Button>
      </StepActions>
    </section>
  );
}

function Checkbox({
  checked,
  onChange,
  label,
  error = null,
  inputRef,
}: {
  checked: boolean;
  onChange: (value: boolean) => void;
  label: string;
  error?: string | null;
  inputRef?: RefObject<HTMLInputElement | null>;
}) {
  const errorId = useId();
  return (
    <div>
      <label className="flex min-h-11 cursor-pointer items-start gap-3 text-body-md text-ink">
        <input
          ref={inputRef}
          type="checkbox"
          checked={checked}
          onChange={(event) => onChange(event.target.checked)}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? errorId : undefined}
          className="mt-0.5 size-5 shrink-0 accent-ink"
        />
        <span>{label}</span>
      </label>
      {error ? (
        <p id={errorId} role="alert" className="ml-8 text-body-sm text-error">
          {error}
        </p>
      ) : null}
    </div>
  );
}

function HomeStep({
  me,
  headingRef,
  onBack,
  onDone,
}: StepProps & { me: Me; onBack: () => void; onDone: () => void }) {
  const { t } = useTranslation();
  const settings = useUpdateSettings();
  const [location, setLocation] = useState<LocationChoice>(() =>
    me.home ? homeChoice(me.home) : readStoredLocation(),
  );
  const place = usePlaceName(location);

  const save = () =>
    settings.mutate(
      { home: { label: storedLabel(location), lat: location.lat, lon: location.lon } },
      { onSuccess: onDone },
    );

  return (
    <section>
      <StepHeading headingRef={headingRef}>{t("onboarding.homeTitle")}</StepHeading>
      <p className="mt-3 text-body-md text-body">{t("onboarding.homeBody")}</p>
      <div className="mt-6">
        <LocationSearchPill
          location={location}
          onLocationChange={setLocation}
          submitLabel={t("location.searchSubmit")}
        />
      </div>
      <p className="mt-2 text-body-md text-ink" aria-live="polite">
        {t("onboarding.homeSelected", { place })}
      </p>
      {settings.isError ? (
        <p role="alert" className="mt-4 text-body-sm text-error">
          {t(`errors.${errorCode(settings.error)}`)}
        </p>
      ) : null}
      <StepActions>
        <Button onClick={save} loading={settings.isPending} loadingLabel={t("common.saving")}>
          {t("common.continue")}
        </Button>
        <Button variant="secondary" onClick={onBack}>
          {t("common.back")}
        </Button>
      </StepActions>
    </section>
  );
}

function MembersStep({
  healthConsent,
  headingRef,
  onBack,
}: StepProps & { healthConsent: boolean; onBack: () => void }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const members = useMembers();
  const [tried, setTried] = useState(false);
  const count = members.data?.length ?? 0;

  const finish = () => {
    setTried(true);
    if (count > 0) void navigate("/");
  };

  return (
    <section>
      <StepHeading headingRef={headingRef}>{t("onboarding.membersTitle")}</StepHeading>
      <p className="mt-3 mb-6 text-body-md text-body">{t("onboarding.membersBody")}</p>
      <FamilyManager healthConsent={healthConsent} headingLevel={3} addVariant="secondary" />
      {tried && count === 0 ? (
        <p role="alert" className="mt-4 text-body-sm text-error">
          {t("onboarding.membersNeedOne")}
        </p>
      ) : null}
      <StepActions>
        <Button onClick={finish}>{t("onboarding.finish")}</Button>
        <Button variant="secondary" onClick={onBack}>
          {t("common.back")}
        </Button>
      </StepActions>
    </section>
  );
}
