import type { ReactNode } from "react";

import { useAuth } from "../../lib/auth";
import { PageSkeleton } from "../ui/PageSkeleton";
import { SignInPrompt } from "../ui/SignInPrompt";

/** Renders `children` for signed-in users and a sign-in prompt for guests. */
export function SignedInOnly({
  message,
  headingLevel = 2,
  children,
}: {
  message: string;
  headingLevel?: 2 | 3;
  children: ReactNode;
}) {
  const { status } = useAuth();
  if (status === "loading") return <PageSkeleton />;
  if (status === "signedOut") return <SignInPrompt message={message} headingLevel={headingLevel} />;
  return <>{children}</>;
}
