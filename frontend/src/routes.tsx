import { lazy } from "react";
import { Navigate, type RouteObject } from "react-router";

import { RootLayout } from "./components/layout/RootLayout";
import { RedirectIfSignedIn } from "./components/layout/RouteGuards";

// Every page is code-split so the first load stays small.
const Login = lazy(() => import("./pages/Login"));
const ResetPassword = lazy(() => import("./pages/ResetPassword"));
const Dashboard = lazy(() => import("./pages/Dashboard"));
const Family = lazy(() => import("./pages/Family"));
const MemberPlan = lazy(() => import("./pages/MemberPlan"));
const Chat = lazy(() => import("./pages/Chat"));
const Impact = lazy(() => import("./pages/Impact"));
const Settings = lazy(() => import("./pages/Settings"));
const Onboarding = lazy(() => import("./pages/Onboarding"));
const NotFound = lazy(() => import("./pages/NotFound"));

/**
 * Access model (docs/IMPLEMENTATION_PLAN.md §4): every page is reachable by everyone.
 * Air data is public; family and personal sections show a sign-in prompt to guests.
 */
export const routes: RouteObject[] = [
  {
    element: <RootLayout />,
    children: [
      { index: true, element: <Dashboard /> },
      { path: "dashboard", element: <Navigate to="/" replace /> },
      {
        element: <RedirectIfSignedIn />,
        children: [{ path: "login", element: <Login /> }],
      },
      { path: "reset-password", element: <ResetPassword /> },
      { path: "onboarding", element: <Onboarding /> },
      { path: "family", element: <Family /> },
      { path: "family/:memberId/plan", element: <MemberPlan /> },
      { path: "chat", element: <Chat /> },
      { path: "impact", element: <Impact /> },
      { path: "settings", element: <Settings /> },
      { path: "*", element: <NotFound /> },
    ],
  },
];
