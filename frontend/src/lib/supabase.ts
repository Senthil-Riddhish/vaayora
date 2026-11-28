import type { SupabaseClient } from "@supabase/supabase-js";

import { isBrowserSafeSupabaseKey } from "./supabaseKey";

/**
 * Supabase is used in the browser ONLY for authentication.
 * App data always goes through the Vaayora API. Only the anon/publishable key is allowed here;
 * a secret key is refused (auth then reports "not configured").
 *
 * The Supabase library is loaded on first use (a separate chunk), so it doesn't weigh on the
 * first page load; the session check starts right after the app shell renders.
 */
const url = import.meta.env.VITE_SUPABASE_URL;
const anonKey = import.meta.env.VITE_SUPABASE_ANON_KEY;
const keyIsSafe = Boolean(anonKey) && isBrowserSafeSupabaseKey(anonKey ?? "");

if (anonKey && !keyIsSafe) {
  console.error(
    "VITE_SUPABASE_ANON_KEY is not a publishable/anon key. Refusing to use it in the browser.",
  );
}

export const supabaseConfigured = Boolean(url && anonKey && keyIsSafe);

let client: Promise<SupabaseClient | null> | null = null;

export function getSupabase(): Promise<SupabaseClient | null> {
  if (!supabaseConfigured || !url || !anonKey) return Promise.resolve(null);
  client ??= import("@supabase/supabase-js").then(({ createClient }) =>
    createClient(url, anonKey, {
      auth: {
        persistSession: true,
        autoRefreshToken: true,
        detectSessionInUrl: true,
        flowType: "pkce",
      },
    }),
  );
  return client;
}
