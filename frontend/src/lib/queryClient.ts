import { QueryClient } from "@tanstack/react-query";

import { ApiError } from "./api";

/** Shared data cache: retries transient failures (not rate limits), no refetch on focus spam. */
export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        retry: (failureCount, error) =>
          failureCount < 2 && !(error instanceof ApiError && error.code === "rate_limited"),
        refetchOnWindowFocus: false,
      },
    },
  });
}
