import { lazy } from "react";
import type { RouteObject } from "react-router";

import { RootLayout } from "./components/layout/RootLayout";
import { RedirectIfSignedIn, RequireAuth } from "./components/layout/RouteGuards";

// Every page is code-split so the first load stays small.
const Landing = lazy(() => import("./pages/Landing"));
const Login = lazy(() => import("./pages/Login"));
const ResetPassword = lazy(() => import("./pages/ResetPassword"));
const Dashboard = lazy(() => import("./pages/Dashboard"));
const Family = lazy(() => import("./pages/Family"));
const Chat = lazy(() => import("./pages/Chat"));
const Impact = lazy(() => import("./pages/Impact"));
const Settings = lazy(() => import("./pages/Settings"));
const NotFound = lazy(() => import("./pages/NotFound"));

export const routes: RouteObject[] = [
  {
    element: <RootLayout />,
    children: [
      {
        element: <RedirectIfSignedIn />,
        children: [
          { index: true, element: <Landing /> },
          { path: "login", element: <Login /> },
        ],
      },
      { path: "reset-password", element: <ResetPassword /> },
      {
        element: <RequireAuth />,
        children: [
          { path: "dashboard", element: <Dashboard /> },
          { path: "family", element: <Family /> },
          { path: "chat", element: <Chat /> },
          { path: "impact", element: <Impact /> },
          { path: "settings", element: <Settings /> },
        ],
      },
      { path: "*", element: <NotFound /> },
    ],
  },
];
