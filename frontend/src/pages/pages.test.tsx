import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { authState, axeViolations, renderApp } from "../test/utils";
import { greetingKey } from "./Dashboard";

describe("routing and access", () => {
  it("home is the public dashboard", async () => {
    const { router } = renderApp("/");
    expect(
      await screen.findByRole("heading", { level: 1, name: "Breathe smarter this winter." }),
    ).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/");
  });

  it("/dashboard redirects home", async () => {
    const { router } = renderApp("/dashboard", authState("signedIn"));
    await screen.findByRole("heading", { level: 1, name: /Good/ });
    expect(router.state.location.pathname).toBe("/");
  });

  it.each([
    ["/family", "Your family", "Sign in to add your family"],
    ["/impact", "Your impact", "Sign in to see the exposure"],
  ])("%s shows a sign-in prompt to guests that returns here", async (path, heading, message) => {
    renderApp(path);
    expect(await screen.findByRole("heading", { level: 1, name: heading })).toBeInTheDocument();
    expect(screen.getByText(new RegExp(message))).toBeInTheDocument();
    const main = screen.getByRole("main");
    expect(within(main).getByRole("link", { name: "Sign in" })).toHaveAttribute(
      "href",
      `/login?returnTo=${encodeURIComponent(path)}`,
    );
  });

  it("settings shows language to guests and asks them to sign in for the account part", async () => {
    renderApp("/settings");
    expect(await screen.findByRole("heading", { level: 1, name: "Settings" })).toBeInTheDocument();
    expect(screen.getAllByRole("group", { name: "Language" }).length).toBeGreaterThan(1);
    expect(screen.getByText(/Sign in to manage your location/)).toBeInTheDocument();
  });

  it("chat page is open to everyone", async () => {
    renderApp("/chat");
    expect(
      await screen.findByRole("heading", { level: 1, name: "Ask Vaayora" }),
    ).toBeInTheDocument();
  });

  it("shows a loading skeleton while the session is being checked", async () => {
    renderApp("/family", authState("loading"));
    expect(await screen.findByText("Loading…")).toBeInTheDocument();
  });

  it("signed-in users going to /login are sent home", async () => {
    const { router } = renderApp("/login", authState("signedIn"));
    await screen.findByRole("heading", { level: 1, name: /Good/ });
    expect(router.state.location.pathname).toBe("/");
  });

  it.each([
    ["/family", "Your family", "No family members yet"],
    ["/impact", "Your impact", "Your impact will appear here"],
    ["/settings", "Settings", "asha@example.com"],
  ])("%s renders its content when signed in", async (path, heading, content) => {
    renderApp(path, authState("signedIn"));
    expect(await screen.findByRole("heading", { level: 1, name: heading })).toBeInTheDocument();
    expect(screen.getByText(content)).toBeInTheDocument();
  });

  it("unknown paths show the not-found page", async () => {
    renderApp("/nope");
    expect(
      await screen.findByRole("heading", { name: "We can’t find that page" }),
    ).toBeInTheDocument();
    expect(document.title).toBe("Page not found · Vaayora");
  });

  it("reset page without a recovery session explains the link is invalid", async () => {
    renderApp("/reset-password");
    expect(await screen.findByText(/This reset link is no longer valid/)).toBeInTheDocument();
  });

  it("reset page with a recovery session shows the new password form", async () => {
    renderApp("/reset-password", authState("signedIn", { isRecovery: true }));
    expect(await screen.findByLabelText("New password")).toBeInTheDocument();
  });
});

describe("dashboard greeting", () => {
  it("greets by time of day", () => {
    expect(greetingKey(8)).toBe("dashboard.greetingMorning");
    expect(greetingKey(13)).toBe("dashboard.greetingAfternoon");
    expect(greetingKey(20)).toBe("dashboard.greetingEvening");
  });
});

describe("accessibility (axe)", () => {
  it.each([
    ["dashboard (guest)", "/", authState("signedOut"), "Breathe smarter"],
    ["dashboard (signed in)", "/", authState("signedIn"), "Good"],
    ["login", "/login", authState("signedOut"), "Welcome to Vaayora"],
    ["family (guest)", "/family", authState("signedOut"), "Your family"],
    ["settings", "/settings", authState("signedIn"), "Settings"],
  ])("%s has no violations", async (_name, path, auth, heading) => {
    const { container } = renderApp(path, auth);
    await screen.findByRole("heading", { level: 1, name: new RegExp(heading) });
    if (path === "/") await screen.findByText("Indian AQI");
    expect(await axeViolations(container)).toEqual([]);
  });
});
