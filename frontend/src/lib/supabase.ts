import { createClient, type SupabaseClient } from "@supabase/supabase-js";

import { isBrowserSafeSupabaseKey } from "./supabaseKey";

/**
 * Supabase is used in the browser ONLY for authentication.
 * App data always goes through the Vaayora API. Only the anon/publishable key is allowed here;
 * a secret key is refused (auth then reports "not configured").
 */
const url = import.meta.env.VITE_SUPABASE_URL;
const anonKey = import.meta.env.VITE_SUPABASE_ANON_KEY;
const keyIsSafe = Boolean(anonKey) && isBrowserSafeSupabaseKey(anonKey ?? "");

if (anonKey && !keyIsSafe) {
  console.error(
    "VITE_SUPABASE_ANON_KEY is not a publishable/anon key. Refusing to use it in the browser.",
  );
}

export const supabase: SupabaseClient | null =
  url && anonKey && keyIsSafe
    ? createClient(url, anonKey, {
        auth: {
          persistSession: true,
          autoRefreshToken: true,
          detectSessionInUrl: true,
          flowType: "pkce",
        },
      })
    : null;
