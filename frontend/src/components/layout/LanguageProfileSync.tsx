import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";

import { hasStoredLanguage, isLanguage } from "../../i18n";
import { useAuth } from "../../lib/auth";
import { useMe, useUpdateSettings } from "../../lib/family";

/**
 * Keeps the profile and the browser in step:
 * - a language switch is saved to the signed-in user's profile (after consent);
 * - on a browser with no saved choice yet (e.g. a new phone), the profile's language is used.
 * Also drops cached personal data (profile, members) as soon as the user is signed out.
 */
export function LanguageProfileSync() {
  const { i18n } = useTranslation();
  const { status } = useAuth();
  const queryClient = useQueryClient();
  const me = useMe();
  const update = useUpdateSettings();
  const latest = useRef({ me: me.data, mutate: update.mutate });
  useEffect(() => {
    latest.current = { me: me.data, mutate: update.mutate };
  });

  useEffect(() => {
    if (status !== "signedOut") return;
    queryClient.removeQueries({ queryKey: ["me"] });
    queryClient.removeQueries({ queryKey: ["members"] });
  }, [status, queryClient]);

  const profileLanguage = me.data?.consent ? me.data.language : null;
  useEffect(() => {
    if (profileLanguage && !hasStoredLanguage() && profileLanguage !== i18n.language) {
      void i18n.changeLanguage(profileLanguage);
    }
  }, [profileLanguage, i18n]);

  useEffect(() => {
    const onChange = (language: string) => {
      const profile = latest.current.me;
      if (profile?.consent && isLanguage(language) && language !== profile.language) {
        latest.current.mutate({ language });
      }
    };
    i18n.on("languageChanged", onChange);
    return () => i18n.off("languageChanged", onChange);
  }, [i18n]);

  return null;
}
