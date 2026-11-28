import type { Session } from "@supabase/supabase-js";
import { createContext, use, useEffect, useMemo, useState, type ReactNode } from "react";

import { getSupabase, supabaseConfigured } from "./supabase";

export type AuthStatus = "loading" | "signedIn" | "signedOut";

export interface AuthState {
  status: AuthStatus;
  session: Session | null;
  /** True after the user opens a password-reset link. */
  isRecovery: boolean;
  /** False when the Supabase env vars are missing. */
  configured: boolean;
  signOut: () => Promise<void>;
}

export const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [status, setStatus] = useState<AuthStatus>(supabaseConfigured ? "loading" : "signedOut");
  const [isRecovery, setIsRecovery] = useState(false);

  useEffect(() => {
    let active = true;
    let unsubscribe = () => {};

    void getSupabase()
      .then((supabase) => {
        if (!active || !supabase) return;
        void supabase.auth.getSession().then(({ data }) => {
          if (!active) return;
          setSession(data.session);
          setStatus(data.session ? "signedIn" : "signedOut");
        });
        const { data } = supabase.auth.onAuthStateChange((event, next) => {
          if (!active) return;
          setSession(next);
          setStatus(next ? "signedIn" : "signedOut");
          if (event === "PASSWORD_RECOVERY") setIsRecovery(true);
          if (event === "SIGNED_OUT") setIsRecovery(false);
        });
        unsubscribe = () => data.subscription.unsubscribe();
      })
      .catch(() => {
        // The sign-in code failed to load (e.g. an old chunk after a deploy): show signed out
        // rather than loading forever.
        if (active) setStatus("signedOut");
      });

    return () => {
      active = false;
      unsubscribe();
    };
  }, []);

  const value = useMemo<AuthState>(
    () => ({
      status,
      session,
      isRecovery,
      configured: supabaseConfigured,
      signOut: async () => {
        await (await getSupabase())?.auth.signOut();
      },
    }),
    [status, session, isRecovery],
  );

  return <AuthContext value={value}>{children}</AuthContext>;
}

export function useAuth(): AuthState {
  const value = use(AuthContext);
  if (!value) throw new Error("useAuth must be used inside <AuthProvider>");
  return value;
}
