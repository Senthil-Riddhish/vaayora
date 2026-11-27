export const MIN_PASSWORD_LENGTH = 8;

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

export type EmailError = "emailRequired" | "emailInvalid";
export type PasswordError = "passwordRequired" | "passwordShort";

export function validateEmail(value: string): EmailError | null {
  const email = value.trim();
  if (!email) return "emailRequired";
  return EMAIL_PATTERN.test(email) ? null : "emailInvalid";
}

export function validatePassword(
  value: string,
  { forNewAccount = false } = {},
): PasswordError | null {
  if (!value) return "passwordRequired";
  if (forNewAccount && value.length < MIN_PASSWORD_LENGTH) return "passwordShort";
  return null;
}
