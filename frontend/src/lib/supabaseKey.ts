/**
 * True only for keys that are safe in a browser: a Supabase publishable key, or a legacy
 * JWT whose `role` is `anon`. Secret keys (`sb_secret_…`, service_role JWTs) are refused.
 */
export function isBrowserSafeSupabaseKey(key: string): boolean {
  if (key.startsWith("sb_secret_")) return false;
  if (key.startsWith("sb_publishable_")) return true;
  const parts = key.split(".");
  if (parts.length !== 3 || !parts[1]) return false;
  try {
    const base64 = parts[1].replace(/-/g, "+").replace(/_/g, "/");
    const payload: unknown = JSON.parse(atob(base64.padEnd(Math.ceil(base64.length / 4) * 4, "=")));
    return (
      typeof payload === "object" &&
      payload !== null &&
      (payload as { role?: unknown }).role === "anon"
    );
  } catch {
    return false;
  }
}
