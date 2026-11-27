import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { authState, axeViolations, renderApp } from "../test/utils";
import { greetingKey } from "./Dashboard";

describe("routing and guards", () => {
  it("sends signed-out visitors from a protected page to login with returnTo", async () => {
    const { router } = renderApp("/chat");
    await screen.findByRole("heading", { name: "Welcome to Vaayora" });
    expect(router.state.location.pathname).toBe("/login");
    expect(router.state.location.search).toBe("?returnTo=%2Fchat");
  });

  it("sends signed-in users from the landing page to the dashboard", async () => {
    const { router } = renderApp("/", authState("signedIn"));
    await screen.findByRole("navigation", { name: "Main" });
    expect(router.state.location.pathname).toBe("/dashboard");
  });

  it("shows a loading skeleton while the session is being checked", async () => {
    renderApp("/dashboard", authState("loading"));
    expect(await screen.findByRole("status")).toHaveTextContent("Loading…");
  });

  it.each([
    ["/family", "Your family"],
    ["/chat", "Ask Vaayora"],
    ["/impact", "Your impact"],
    ["/settings", "Settings"],
  ])("%s renders its page", async (path, heading) => {
    renderApp(path, authState("signedIn"));
    expect(await screen.findByRole("heading", { level: 1, name: heading })).toBeInTheDocument();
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

describe("dashboard", () => {
  it("greets by time of day", () => {
    expect(greetingKey(8)).toBe("dashboard.greetingMorning");
    expect(greetingKey(13)).toBe("dashboard.greetingAfternoon");
    expect(greetingKey(20)).toBe("dashboard.greetingEvening");
  });

  it("sets the tab title", async () => {
    renderApp("/dashboard", authState("signedIn"));
    await screen.findByText("Your air plan will appear here");
    expect(document.title).toBe("Dashboard · Vaayora");
  });
});

describe("accessibility (axe)", () => {
  it.each([
    ["landing", "/", authState("signedOut"), "Breathe smarter this winter."],
    ["login", "/login", authState("signedOut"), "Welcome to Vaayora"],
    ["dashboard", "/dashboard", authState("signedIn"), "Good"],
    ["settings", "/settings", authState("signedIn"), "Settings"],
  ])("%s has no violations", async (_name, path, auth, heading) => {
    const { container } = renderApp(path, auth);
    await screen.findByRole("heading", { level: 1, name: new RegExp(heading) });
    expect(await axeViolations(container)).toEqual([]);
  });
});
