import type { Session } from "@supabase/supabase-js";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import axe from "axe-core";
import { createMemoryRouter } from "react-router";
import { RouterProvider } from "react-router/dom";
import { vi } from "vitest";

import { AuthContext, type AuthState, type AuthStatus } from "../lib/auth";
import { routes } from "../routes";

export function fakeSession(email = "asha@example.com"): Session {
  return {
    access_token: "test-access-token",
    user: { id: "11111111-1111-4111-8111-111111111111", email },
  } as unknown as Session;
}

export function authState(status: AuthStatus, overrides: Partial<AuthState> = {}): AuthState {
  return {
    status,
    session: status === "signedIn" ? fakeSession() : null,
    isRecovery: false,
    configured: true,
    signOut: vi.fn().mockResolvedValue(undefined),
    ...overrides,
  };
}

/**
 * Renders the real route tree at `path` with a fixed auth state.
 * `visited` records every path the app navigated to (the fixed auth state means route guards
 * may redirect afterwards, so tests assert on navigation intent, not only the final URL).
 */
export function renderApp(path: string, auth: AuthState = authState("signedOut")) {
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  const visited: string[] = [];
  router.subscribe((state) => {
    visited.push(state.location.pathname);
  });
  // Fresh cache per test; no retries so error states show immediately.
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const utils = render(
    <QueryClientProvider client={queryClient}>
      <AuthContext value={auth}>
        <RouterProvider router={router} />
      </AuthContext>
    </QueryClientProvider>,
  );
  return { ...utils, router, visited };
}

/**
 * Runs axe on a container. Colour contrast is checked by design-token review instead
 * (jsdom cannot compute rendered colours).
 */
export async function axeViolations(container: Element): Promise<string[]> {
  const results = await axe.run(container, {
    rules: { "color-contrast": { enabled: false } },
  });
  return results.violations.map((violation) => `${violation.id}: ${violation.help}`);
}
