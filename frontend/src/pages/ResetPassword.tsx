import { useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router";

import { Button, ButtonLink } from "../components/ui/Button";
import { PageSkeleton } from "../components/ui/PageSkeleton";
import { TextInput } from "../components/ui/TextInput";
import { useAuth } from "../lib/auth";
import { authErrorCode, type AuthErrorCode } from "../lib/authErrors";
import { DEFAULT_SIGNED_IN_PATH } from "../lib/returnTo";
import { getSupabase } from "../lib/supabase";
import { useDocumentTitle } from "../lib/useDocumentTitle";
import { validatePassword, type PasswordError } from "../lib/validation";

/** Opened from the reset email. Supabase signs the user in with a recovery session first. */
export default function ResetPassword() {
  const { t } = useTranslation();
  useDocumentTitle(t("reset.pageTitle"));
  const navigate = useNavigate();
  const { status, isRecovery } = useAuth();

  const [password, setPassword] = useState("");
  const [passwordError, setPasswordError] = useState<PasswordError | null>(null);
  const [formError, setFormError] = useState<AuthErrorCode | "notConfigured" | null>(null);
  const [busy, setBusy] = useState(false);
  const passwordRef = useRef<HTMLInputElement>(null);

  if (status === "loading") return <PageSkeleton />;

  const onSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (busy) return;
    setFormError(null);
    const error = validatePassword(password, { forNewAccount: true });
    setPasswordError(error);
    if (error) {
      passwordRef.current?.focus();
      return;
    }
    const supabase = await getSupabase();
    if (!supabase) {
      setFormError("notConfigured");
      return;
    }
    setBusy(true);
    const result = await supabase.auth.updateUser({ password });
    setBusy(false);
    if (result.error) setFormError(authErrorCode(result.error));
    else void navigate(DEFAULT_SIGNED_IN_PATH, { replace: true });
  };

  const canReset = status === "signedIn" && isRecovery;

  return (
    <div className="flex justify-center px-4 py-12 tablet:py-section">
      <div className="w-full max-w-[440px] rounded-md border border-hairline p-6 shadow-float tablet:p-8">
        <h1 className="text-display-sm text-ink">{t("reset.title")}</h1>
        {canReset ? (
          <form
            noValidate
            onSubmit={(event) => void onSubmit(event)}
            className="mt-6 flex flex-col gap-5"
          >
            <TextInput
              ref={passwordRef}
              label={t("reset.newPassword")}
              type="password"
              autoComplete="new-password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              hint={t("login.passwordHint")}
              error={passwordError ? t(`login.errors.${passwordError}`) : null}
            />
            {formError ? (
              <p
                role="alert"
                className="rounded-sm bg-surface-soft px-4 py-3 text-body-sm text-error"
              >
                {t(`login.errors.${formError}`)}
              </p>
            ) : null}
            <Button type="submit" fullWidth loading={busy} loadingLabel={t("login.working")}>
              {t("reset.save")}
            </Button>
          </form>
        ) : (
          <div className="mt-4 flex flex-col items-start gap-6">
            <p className="text-body-md text-body">{t("reset.linkInvalid")}</p>
            <ButtonLink to="/login" variant="secondary">
              {t("reset.backToSignIn")}
            </ButtonLink>
          </div>
        )}
      </div>
    </div>
  );
}
