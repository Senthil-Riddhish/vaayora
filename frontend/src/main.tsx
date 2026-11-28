import "@fontsource-variable/inter";
import "./styles/index.css";
import { i18nReady } from "./i18n";

import { QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter } from "react-router";
import { RouterProvider } from "react-router/dom";

import { AuthProvider } from "./lib/auth";
import { createQueryClient } from "./lib/queryClient";
import { routes } from "./routes";

const router = createBrowserRouter(routes);
const queryClient = createQueryClient();
const root = document.getElementById("root");

function render(root: HTMLElement) {
  createRoot(root).render(
    <StrictMode>
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <RouterProvider router={router} />
        </AuthProvider>
      </QueryClientProvider>
    </StrictMode>,
  );
}

// Hindi readers wait for their text (one small file) so the page never flashes English.
if (root) {
  void i18nReady.finally(() => render(root));
}
