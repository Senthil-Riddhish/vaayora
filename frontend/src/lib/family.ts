import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo } from "react";
import { useNavigate } from "react-router";

import { ApiError, accountApi, type Me, type Member, type MemberIn, type MemberPatch } from "./api";
import { useAuth } from "./auth";
import { authErrorCode } from "./authErrors";
import { getSupabase } from "./supabase";

/**
 * Signed-in data (profile, consent, family members). Every call carries the current Supabase
 * access token; cached data is keyed by user id so one account never sees another's cache.
 */
export function useAccountApi() {
  const { session } = useAuth();
  const token = session?.access_token ?? null;
  return useMemo(() => accountApi(token), [token]);
}

function useUserKey() {
  const { status, session } = useAuth();
  return { enabled: status === "signedIn", userId: session?.user.id ?? "anon" };
}

export function useMe() {
  const account = useAccountApi();
  const { enabled, userId } = useUserKey();
  return useQuery({
    queryKey: ["me", userId],
    queryFn: ({ signal }) => account.me(signal),
    enabled,
    staleTime: 5 * 60_000,
  });
}

export function useMembers() {
  const account = useAccountApi();
  const { enabled, userId } = useUserKey();
  return useQuery({
    queryKey: ["members", userId],
    queryFn: ({ signal }) => account.members(signal),
    enabled,
    staleTime: 5 * 60_000,
  });
}

/** Keeps the cached profile and member list in step after a change. */
function useRefresh() {
  const queryClient = useQueryClient();
  const { userId } = useUserKey();
  return {
    setMe: (me: Me) => queryClient.setQueryData(["me", userId], me),
    members: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: ["members", userId] }),
        queryClient.invalidateQueries({ queryKey: ["me", userId] }),
      ]),
  };
}

export function useGiveConsent() {
  const account = useAccountApi();
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (health: boolean) => account.giveConsent(health),
    onSuccess: async (me) => {
      refresh.setMe(me);
      await refresh.members(); // turning health off deletes stored conditions
    },
  });
}

export function useUpdateSettings() {
  const account = useAccountApi();
  const refresh = useRefresh();
  return useMutation({
    mutationFn: account.updateSettings,
    onSuccess: (me) => refresh.setMe(me),
  });
}

export function useSaveMember() {
  const account = useAccountApi();
  const refresh = useRefresh();
  return useMutation({
    mutationFn: ({ id, member }: { id: string | null; member: MemberIn }): Promise<Member> =>
      id ? account.updateMember(id, member satisfies MemberPatch) : account.createMember(member),
    onSuccess: () => refresh.members(),
  });
}

export function useDeleteMember() {
  const account = useAccountApi();
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (id: string) => account.deleteMember(id),
    onSuccess: () => refresh.members(),
  });
}

/** Only a rejected password is "wrong password"; rate limits and outages say what they are. */
function passwordCheckError(error: unknown): ApiError {
  switch (authErrorCode(error)) {
    case "invalidCredentials":
      return new ApiError("wrong_password", 400);
    case "rateLimited":
      return new ApiError("rate_limited", 429);
    case "network":
      return new ApiError("network", 0);
    default:
      return new ApiError("generic", 0);
  }
}

export function useDeleteAccount() {
  const queryClient = useQueryClient();
  const { signOut, session } = useAuth();
  const navigate = useNavigate();
  return useMutation({
    // The backend only deletes after a fresh sign-in: confirm the password first, then use
    // the new session's token.
    mutationFn: async (password: string) => {
      const supabase = await getSupabase();
      const email = session?.user.email;
      if (!supabase || !email) throw new ApiError("auth_unavailable", 0);
      const { data, error } = await supabase.auth.signInWithPassword({ email, password });
      if (error) throw passwordCheckError(error);
      if (!data.session) throw new ApiError("wrong_password", 400);
      await accountApi(data.session.access_token).deleteAccount();
    },
    onSuccess: async () => {
      // Go home first: signing out unmounts the Settings page, so a later redirect would never run.
      await navigate("/", { replace: true });
      queryClient.clear();
      await signOut();
    },
    onError: (error) => {
      // Data already deleted (only the login remained): don't keep showing it from the cache.
      if (error instanceof ApiError && error.code === "account_delete_partial") {
        queryClient.removeQueries({ queryKey: ["members"] });
        void queryClient.invalidateQueries({ queryKey: ["me"] });
      }
    },
  });
}
