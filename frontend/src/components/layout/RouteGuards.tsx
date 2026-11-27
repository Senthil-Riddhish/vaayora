import { Navigate, Outlet } from "react-router";

import { useAuth } from "../../lib/auth";
import { DEFAULT_SIGNED_IN_PATH } from "../../lib/returnTo";
import { PageSkeleton } from "../ui/PageSkeleton";

/** Login is for signed-out visitors; signed-in users go home. */
export function RedirectIfSignedIn() {
  const { status } = useAuth();
  if (status === "loading") return <PageSkeleton />;
  if (status === "signedIn") return <Navigate to={DEFAULT_SIGNED_IN_PATH} replace />;
  return <Outlet />;
}
