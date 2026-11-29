import { useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate, useSearchParams } from "react-router";

import { Button } from "../components/ui/Button";
import { TextInput } from "../components/ui/TextInput";
import { authErrorCode, type AuthErrorCode } from "../lib/authErrors";
import { safeReturnTo } from "../lib/returnTo";
import { getSupabase } from "../lib/supabase";
import { useDocumentTitle } from "../lib/useDocumentTitle";
import {
  validateEmail,
  validatePassword,
  type EmailError,
  type PasswordError,
} from "../lib/validation";

type Mode = "signIn" | "signUp";
type FormError = AuthErrorCode | "notConfigured";
type Notice = { kind: "checkEmail" | "resetSent"; email: string };

export default function Login() {
  const { t } = useTranslation();
  useDocumentTitle(t("login.pageTitle"));
  const navigate = useNavigate();
  const [params] = useSearchParams();

  const [mode, setMode] = useState<Mode>("signIn");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [emailError, setEmailError] = useState<EmailError | null>(null);
  const [passwordError, setPasswordError] = useState<PasswordError | null>(null);
  const [formError, setFormError] = useState<FormError | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [busy, setBusy] = useState(false);
  const emailRef = useRef<HTMLInputElement>(null);
  const passwordRef = useRef<HTMLInputElement>(null);

  const switchMode = (next: Mode) => {
    setMode(next);
    setFormError(null);
    setNotice(null);
    setPasswordError(null);
  };

  const onSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (busy) return;
    setFormError(null);
    setNotice(null);
    const nextEmailError = validateEmail(email);
    const nextPasswordError = validatePassword(password, { forNewAccount: mode === "signUp" });
    setEmailError(nextEmailError);
    setPasswordError(nextPasswordError);
    if (nextEmailError || nextPasswordError) {
      // Move focus to the first invalid field so its error is announced.
      (nextEmailError ? emailRef : passwordRef).current?.focus();
      return;
    }
    const supabase = await getSupabase();
    if (!supabase) {
      setFormError("notConfigured");
      return;
    }

    setBusy(true);
    const credentials = { email: email.trim(), password };
    const { data, error } =
      mode === "signIn"
        ? await supabase.auth.signInWithPassword(credentials)
        : await supabase.auth.signUp(credentials);
    setBusy(false);

    if (error) {
      const code = authErrorCode(error);
      if (mode === "signUp" && code === "userExists") {
        // Same answer as a new sign-up: nobody can use this form to find out who has an account.
        setNotice({ kind: "checkEmail", email: credentials.email });
        return;
      }
      setFormError(code);
      return;
    }
    if (data.session) {
      void navigate(safeReturnTo(params.get("returnTo")), { replace: true });
    } else {
      setNotice({ kind: "checkEmail", email: credentials.email });
    }
  };

  const onForgotPassword = async () => {
    if (busy) return;
    setFormError(null);
    setNotice(null);
    const nextEmailError = validateEmail(email);
    setEmailError(nextEmailError);
    if (nextEmailError) {
      emailRef.current?.focus();
      return;
    }
    const supabase = await getSupabase();
    if (!supabase) {
      setFormError("notConfigured");
      return;
    }
    setBusy(true);
    const { error } = await supabase.auth.resetPasswordForEmail(email.trim(), {
      redirectTo: `${window.location.origin}/reset-password`,
    });
    setBusy(false);
    if (error) setFormError(authErrorCode(error));
    else setNotice({ kind: "resetSent", email: email.trim() });
  };

  return (
    <div className="flex justify-center px-4 py-12 tablet:py-section">
      <div className="w-full max-w-[440px] rounded-md border border-hairline p-6 shadow-float tablet:p-8">
        <img
          src="/brand/logo-full-200.png"
          alt=""
          width={100}
          height={80}
          className="mx-auto h-20 w-auto"
        />
        <h1 className="mt-6 text-center text-display-sm text-ink">{t("login.title")}</h1>

        <div
          role="group"
          aria-label={t("login.modeLabel")}
          className="mt-6 grid grid-cols-2 rounded-full border border-hairline p-0.5"
        >
          {(["signIn", "signUp"] as const).map((value) => (
            <button
              key={value}
              type="button"
              aria-pressed={mode === value}
              onClick={() => switchMode(value)}
              className={[
                "min-h-11 rounded-full text-button-sm transition-colors duration-150 motion-reduce:transition-none",
                mode === value ? "bg-ink text-canvas" : "text-muted hover:text-ink",
              ].join(" ")}
            >
              {value === "signIn" ? t("login.modeSignIn") : t("login.modeSignUp")}
            </button>
          ))}
        </div>

        <form
          noValidate
          onSubmit={(event) => void onSubmit(event)}
          className="mt-6 flex flex-col gap-5"
        >
          <TextInput
            ref={emailRef}
            label={t("login.email")}
            type="email"
            name="email"
            autoComplete="email"
            inputMode="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            error={emailError ? t(`login.errors.${emailError}`) : null}
          />
          <TextInput
            ref={passwordRef}
            label={t("login.password")}
            type="password"
            name="password"
            autoComplete={mode === "signIn" ? "current-password" : "new-password"}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            {...(mode === "signUp" ? { hint: t("login.passwordHint") } : {})}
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
          <div aria-live="polite">
            {notice ? (
              <p className="rounded-sm bg-surface-soft px-4 py-3 text-body-sm text-ink">
                {notice.kind === "checkEmail"
                  ? t("login.checkEmail", { email: notice.email })
                  : t("login.resetSent", { email: notice.email })}
              </p>
            ) : null}
          </div>

          <Button type="submit" fullWidth loading={busy} loadingLabel={t("login.working")}>
            {t("login.continue")}
          </Button>
        </form>

        <div className="mt-4 flex flex-col items-center gap-3">
          {mode === "signIn" ? (
            <Button variant="tertiary" size="sm" onClick={() => void onForgotPassword()}>
              {t("login.forgotPassword")}
            </Button>
          ) : null}
          <p className="text-body-sm text-muted">{t("login.privacyNote")}</p>
        </div>
      </div>
    </div>
  );
}
