import { afterEach, describe, expect, it, vi } from "vitest";

const { createClient } = vi.hoisted(() => ({
  createClient: vi.fn(() => ({ auth: {} })),
}));
vi.mock("@supabase/supabase-js", () => ({ createClient }));

const URL_NAME = "VITE_SUPABASE_URL";
const KEY_NAME = "VITE_SUPABASE_ANON_KEY";

/** Settings are read when the module loads, so each case loads it fresh. */
async function load(url: string, key: string) {
  vi.stubEnv(URL_NAME, url);
  vi.stubEnv(KEY_NAME, key);
  vi.resetModules();
  vi.spyOn(console, "error").mockImplementation(() => {});
  return import("./supabase");
}

describe("getSupabase", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.restoreAllMocks();
    createClient.mockClear();
  });

  it.each([
    ["no URL", "", "sb_publishable_test"],
    ["no key", "https://x.supabase.test", ""],
    ["a secret key", "https://x.supabase.test", "sb_secret_never_in_a_browser"],
  ])("is off with %s and never loads the library", async (_, url, key) => {
    const { getSupabase, supabaseConfigured } = await load(url, key);
    expect(supabaseConfigured).toBe(false);
    await expect(getSupabase()).resolves.toBeNull();
    expect(createClient).not.toHaveBeenCalled();
  });

  it("creates one client on first use and reuses it", async () => {
    const { getSupabase, supabaseConfigured } = await load(
      "https://x.supabase.test",
      "sb_publishable_test",
    );
    expect(supabaseConfigured).toBe(true);
    expect(createClient).not.toHaveBeenCalled(); // nothing loaded until needed
    const first = getSupabase();
    expect(getSupabase()).toBe(first);
    await first;
    expect(createClient).toHaveBeenCalledTimes(1);
    expect(createClient).toHaveBeenCalledWith("https://x.supabase.test", "sb_publishable_test", {
      auth: {
        persistSession: true,
        autoRefreshToken: true,
        detectSessionInUrl: true,
        flowType: "pkce",
      },
    });
  });
});
