import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { type ImpactOptionCode, type PlanDay } from "./api";
import { useAuth } from "./auth";
import { useAccountApi } from "./family";
import { localDateIso, localMonthIso } from "./format";

/**
 * Daily plans and impact for the signed-in family. Every number comes from the backend; this
 * file only fetches and caches (keyed by user id, like the family data).
 */
function useUser() {
  const { status, session } = useAuth();
  return { enabled: status === "signedIn", userId: session?.user.id ?? "anon" };
}

const FRESH_FOR = 10 * 60_000;

export function usePlans(day: PlanDay, enabled = true) {
  const account = useAccountApi();
  const user = useUser();
  return useQuery({
    queryKey: ["plans", user.userId, day],
    queryFn: ({ signal }) => account.plans(day, signal),
    enabled: user.enabled && enabled,
    staleTime: FRESH_FOR,
    retry: false,
  });
}

export function useMemberPlan(memberId: string, day: PlanDay) {
  const account = useAccountApi();
  const user = useUser();
  return useQuery({
    queryKey: ["plan", user.userId, memberId, day],
    queryFn: ({ signal }) => account.memberPlan(memberId, day, signal),
    enabled: user.enabled,
    staleTime: FRESH_FOR,
    retry: false,
    placeholderData: keepPreviousData,
  });
}

/**
 * AI-written explanations for the full plan page. Asked only once the plan itself has loaded
 * (never for the Dashboard); failures simply leave the plan's own text in place.
 */
export function useMemberStory(
  memberId: string,
  day: PlanDay,
  language: "en" | "hi",
  enabled: boolean,
) {
  const account = useAccountApi();
  const user = useUser();
  return useQuery({
    queryKey: ["plan-story", user.userId, memberId, day, language],
    queryFn: ({ signal }) => account.memberStory(memberId, day, language, signal),
    enabled: user.enabled && enabled,
    staleTime: FRESH_FOR,
    retry: false,
  });
}

export function useImpactOptions() {
  const account = useAccountApi();
  const user = useUser();
  const today = localDateIso();
  return useQuery({
    queryKey: ["impact-options", user.userId, today],
    queryFn: ({ signal }) => account.impactOptions(today, signal),
    enabled: user.enabled,
  });
}

export function useImpactSummary() {
  const account = useAccountApi();
  const user = useUser();
  const month = localMonthIso();
  return useQuery({
    queryKey: ["impact-summary", user.userId, month],
    queryFn: ({ signal }) => account.impactSummary(month, signal),
    enabled: user.enabled,
  });
}

export function useRecordAction() {
  const account = useAccountApi();
  const queryClient = useQueryClient();
  const { userId } = useUser();
  return useMutation({
    mutationFn: ({ memberId, option }: { memberId: string; option: ImpactOptionCode }) =>
      account.recordAction(memberId, option, localDateIso()),
    onSettled: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: ["impact-options", userId] }),
        queryClient.invalidateQueries({ queryKey: ["impact-summary", userId] }),
      ]),
  });
}
