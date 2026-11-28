import { defineConfig, devices } from "@playwright/test";

import { ANON_KEY, API, SUPABASE } from "./e2e/fakeBackend";

/**
 * End-to-end journeys against the real app with fake servers (e2e/fakeBackend.ts): no real
 * accounts, keys or data. Desktop and a 320 px phone; English and Hindi inside the specs.
 */
const PORT = 4173;
const CI = Boolean(process.env.CI);

export default defineConfig({
  testDir: "e2e",
  fullyParallel: true,
  forbidOnly: CI,
  retries: CI ? 1 : 0,
  reporter: CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: `http://localhost:${PORT}`,
    trace: "retain-on-failure",
    locale: "en-IN",
    timezoneId: "Asia/Kolkata",
  },
  projects: [
    {
      name: "desktop",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1280, height: 800 } },
    },
    {
      name: "phone",
      use: { ...devices["Desktop Chrome"], viewport: { width: 320, height: 720 }, hasTouch: true },
    },
  ],
  webServer: {
    command: `npx vite --port ${PORT} --strictPort`,
    port: PORT,
    reuseExistingServer: !CI,
    env: {
      VITE_API_BASE_URL: API,
      VITE_SUPABASE_URL: SUPABASE,
      VITE_SUPABASE_ANON_KEY: ANON_KEY,
      VITE_PRIVACY_CONTACT_EMAIL: "privacy@example.org",
    },
  },
});
