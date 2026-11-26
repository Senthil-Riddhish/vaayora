import { Navigate, Outlet, useLocation } from "react-router";

import { useAuth } from "../../lib/auth";
import { DEFAULT_SIGNED_IN_PATH } from "../../lib/returnTo";
import { PageSkeleton } from "../ui/PageSkeleton";

/** Signed-out visitors are sent to /login and come back to the page they asked for. */
export function RequireAuth() {
  const { status } = useAuth();
  const location = useLocation();
  if (status === "loading") return <PageSkeleton />;
  if (status === "signedOut") {
    const returnTo = encodeURIComponent(location.pathname + location.search);
    return <Navigate to={`/login?returnTo=${returnTo}`} replace />;
  }
  return <Outlet />;
}

/** Landing and Login are for signed-out visitors; signed-in users go to the dashboard. */
export function RedirectIfSignedIn() {
  const { status } = useAuth();
  if (status === "loading") return <PageSkeleton />;
  if (status === "signedIn") return <Navigate to={DEFAULT_SIGNED_IN_PATH} replace />;
  return <Outlet />;
}
