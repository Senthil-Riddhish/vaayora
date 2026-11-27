export const DEFAULT_SIGNED_IN_PATH = "/dashboard";

// Control characters and backslashes are stripped or reinterpreted by URL parsing
// (e.g. "/\t/evil.example" resolves to https://evil.example), so reject them outright.
// eslint-disable-next-line no-control-regex
const UNSAFE_CHARS = /[\u0000-\u001F\u007F\\]/;

/**
 * Only same-origin paths are allowed after sign-in (prevents open redirects such as
 * `//evil.example`, `https://evil.example` or `/\t/evil.example`).
 * Returns a normalised `pathname + search + hash` from the parsed URL.
 */
export function safeReturnTo(value: string | null | undefined): string {
  if (!value || !value.startsWith("/") || UNSAFE_CHARS.test(value)) {
    return DEFAULT_SIGNED_IN_PATH;
  }
  let decoded: string;
  try {
    decoded = decodeURIComponent(value);
  } catch {
    return DEFAULT_SIGNED_IN_PATH;
  }
  if (UNSAFE_CHARS.test(decoded)) return DEFAULT_SIGNED_IN_PATH;

  const origin = window.location.origin;
  let url: URL;
  try {
    url = new URL(value, origin);
  } catch {
    return DEFAULT_SIGNED_IN_PATH;
  }
  if (url.origin !== origin || url.pathname.startsWith("/login")) {
    return DEFAULT_SIGNED_IN_PATH;
  }
  return url.pathname + url.search + url.hash;
}
