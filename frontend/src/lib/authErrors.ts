/** Maps Supabase auth errors to our i18n error codes (never shows raw server text). */
export type AuthErrorCode =
  | "invalidCredentials"
  | "userExists"
  | "weakPassword"
  | "emailInvalid"
  | "rateLimited"
  | "network"
  | "generic";

interface AuthErrorLike {
  code?: string | undefined;
  status?: number | undefined;
  name?: string | undefined;
}

const BY_CODE: Record<string, AuthErrorCode> = {
  invalid_credentials: "invalidCredentials",
  user_already_exists: "userExists",
  email_exists: "userExists",
  weak_password: "weakPassword",
  email_address_invalid: "emailInvalid",
  validation_failed: "emailInvalid",
  over_request_rate_limit: "rateLimited",
  over_email_send_rate_limit: "rateLimited",
};

export function authErrorCode(error: unknown): AuthErrorCode {
  if (!error || typeof error !== "object") return "generic";
  const { code, status, name } = error as AuthErrorLike;
  if (code && code in BY_CODE) return BY_CODE[code] ?? "generic";
  if (status === 429) return "rateLimited";
  if (name === "AuthRetryableFetchError" || status === 0) return "network";
  return "generic";
}
