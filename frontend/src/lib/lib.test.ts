import { describe, expect, it } from "vitest";

import { authErrorCode } from "./authErrors";
import { DEFAULT_SIGNED_IN_PATH, safeReturnTo } from "./returnTo";
import { isBrowserSafeSupabaseKey } from "./supabaseKey";
import { validateEmail, validatePassword } from "./validation";

describe("safeReturnTo", () => {
  it.each([
    ["/family", "/family"],
    ["/chat?q=1", "/chat?q=1"],
    [null, DEFAULT_SIGNED_IN_PATH],
    ["", DEFAULT_SIGNED_IN_PATH],
    ["https://evil.example", DEFAULT_SIGNED_IN_PATH],
    ["//evil.example", DEFAULT_SIGNED_IN_PATH],
    ["/\\evil.example", DEFAULT_SIGNED_IN_PATH],
    ["/login?returnTo=/x", DEFAULT_SIGNED_IN_PATH],
    ["/\t/evil.example", DEFAULT_SIGNED_IN_PATH],
    ["/\n/evil.example", DEFAULT_SIGNED_IN_PATH],
    ["/%09/evil.example", DEFAULT_SIGNED_IN_PATH],
    ["/%5Cevil.example", DEFAULT_SIGNED_IN_PATH],
    ["/%E0%A4%A", DEFAULT_SIGNED_IN_PATH],
    ["javascript:alert(1)", DEFAULT_SIGNED_IN_PATH],
    ["/family#top", "/family#top"],
  ])("%s -> %s", (input, expected) => {
    expect(safeReturnTo(input)).toBe(expected);
  });
});

describe("isBrowserSafeSupabaseKey", () => {
  // Fake unsigned tokens built in the test; only the payload's role matters.
  const jwt = (role: string) => `x.${btoa(JSON.stringify({ role })).replace(/=+$/, "")}.y`;

  it.each([
    ["sb_publishable_abc123", true],
    ["sb_secret_abc123", false],
    [jwt("anon"), true],
    [jwt("service_role"), false],
    ["not-a-key", false],
    ["a.%%%.b", false],
  ])("%s -> %s", (key, expected) => {
    expect(isBrowserSafeSupabaseKey(key)).toBe(expected);
  });
});

describe("validation", () => {
  it("checks email", () => {
    expect(validateEmail("")).toBe("emailRequired");
    expect(validateEmail("  ")).toBe("emailRequired");
    expect(validateEmail("asha@")).toBe("emailInvalid");
    expect(validateEmail(" asha@example.com ")).toBeNull();
  });

  it("checks password; length only for new accounts", () => {
    expect(validatePassword("")).toBe("passwordRequired");
    expect(validatePassword("short")).toBeNull();
    expect(validatePassword("short", { forNewAccount: true })).toBe("passwordShort");
    expect(validatePassword("long-enough", { forNewAccount: true })).toBeNull();
  });
});

describe("authErrorCode", () => {
  it.each([
    [{ code: "invalid_credentials" }, "invalidCredentials"],
    [{ code: "user_already_exists" }, "userExists"],
    [{ code: "weak_password" }, "weakPassword"],
    [{ code: "over_email_send_rate_limit" }, "rateLimited"],
    [{ status: 429 }, "rateLimited"],
    [{ name: "AuthRetryableFetchError" }, "network"],
    [{ code: "something_new" }, "generic"],
    [null, "generic"],
    ["oops", "generic"],
  ])("%j -> %s", (input, expected) => {
    expect(authErrorCode(input)).toBe(expected);
  });
});
