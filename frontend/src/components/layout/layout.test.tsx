import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";

import { API_BASE_URL } from "../../lib/api";
import { server } from "../../test/server";
import { authState, renderApp } from "../../test/utils";

describe("top bar — signed out", () => {
  it("shows logo, all four sections, language selector, Sign in and the menu", async () => {
    renderApp("/family");
    expect(await screen.findByRole("link", { name: "Vaayora home" })).toHaveAttribute("href", "/");
    expect(screen.getByRole("group", { name: "Language" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/login");
    const nav = screen.getByRole("navigation", { name: "Main" });
    expect(within(nav).getAllByRole("link")).toHaveLength(4);
    expect(within(nav).getByRole("link", { name: "Family" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(screen.queryByRole("button", { name: "Account menu" })).not.toBeInTheDocument();
  });

  it("mobile menu offers Sign in instead of Sign out", async () => {
    const user = userEvent.setup();
    renderApp("/");
    await user.click(await screen.findByRole("button", { name: "Menu" }));
    const sheet = screen.getAllByRole("navigation", { name: "Main" })[1];
    if (!sheet) throw new Error("menu sheet missing");
    expect(within(sheet).getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/login");
    expect(within(sheet).queryByRole("button", { name: "Sign out" })).not.toBeInTheDocument();
  });
});

describe("top bar — signed in", () => {
  it("shows the four sections in order and marks the current one", async () => {
    renderApp("/family", authState("signedIn"));
    const nav = await screen.findByRole("navigation", { name: "Main" });
    const links = within(nav).getAllByRole("link");
    expect(links.map((link) => link.textContent)).toEqual([
      "Dashboard",
      "Family",
      "Chat",
      "Impact",
    ]);
    expect(within(nav).getByRole("link", { name: "Family" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(screen.queryByRole("link", { name: "Sign in" })).not.toBeInTheDocument();
  });

  it("account menu opens, shows the email, and closes with Escape", async () => {
    const user = userEvent.setup();
    renderApp("/", authState("signedIn"));
    const trigger = await screen.findByRole("button", { name: "Account menu" });
    expect(trigger).toHaveAttribute("aria-expanded", "false");

    await user.click(trigger);
    expect(trigger).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("Signed in as asha@example.com")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Settings" })).toHaveAttribute("href", "/settings");

    await user.keyboard("{Escape}");
    expect(trigger).toHaveAttribute("aria-expanded", "false");
    expect(trigger).toHaveFocus();
  });

  it("sign out calls the auth provider and returns to the landing page", async () => {
    const user = userEvent.setup();
    const auth = authState("signedIn");
    const { visited } = renderApp("/", auth);
    await user.click(await screen.findByRole("button", { name: "Account menu" }));
    await user.click(screen.getByRole("button", { name: "Sign out" }));
    expect(auth.signOut).toHaveBeenCalledOnce();
    expect(visited).toContain("/");
  });

  it("mobile menu toggles and lists the sections", async () => {
    const user = userEvent.setup();
    renderApp("/", authState("signedIn"));
    const toggle = await screen.findByRole("button", { name: "Menu" });
    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(toggle).toHaveAccessibleName("Menu");
    const navs = screen.getAllByRole("navigation", { name: "Main" });
    expect(navs).toHaveLength(2);
    await user.keyboard("{Escape}");
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(toggle).toHaveFocus();
  });

  it("account menu closes when keyboard focus leaves it", async () => {
    const user = userEvent.setup();
    renderApp("/", authState("signedIn"));
    const trigger = await screen.findByRole("button", { name: "Account menu" });
    await user.click(trigger);
    expect(trigger).toHaveAttribute("aria-expanded", "true");
    await user.tab(); // Settings
    await user.tab(); // Sign out
    await user.tab(); // leaves the panel
    expect(trigger).toHaveAttribute("aria-expanded", "false");
  });

  it("moves focus to main content after navigating", async () => {
    const user = userEvent.setup();
    renderApp("/", authState("signedIn"));
    await screen.findByRole("heading", { level: 1 });
    const [familyTab] = screen.getAllByRole("link", { name: "Family" });
    if (!familyTab) throw new Error("Family tab missing");
    await user.click(familyTab);
    await screen.findByRole("heading", { level: 1, name: /family/i });
    expect(document.getElementById("main")).toHaveFocus();
  });
});

describe("skip link and footer", () => {
  it("has a skip link to main content and the medical-advice note", async () => {
    renderApp("/");
    await screen.findByRole("heading", { level: 1 });
    expect(screen.getByRole("link", { name: "Skip to main content" })).toHaveAttribute(
      "href",
      "#main",
    );
    expect(screen.getByText("Vaayora gives guidance, not medical advice.")).toBeInTheDocument();
  });
});

describe("Server waking notice", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("appears only when the server is slow to answer, and goes when it does", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let answer: () => void = () => {};
    server.use(
      http.get(`${API_BASE_URL}/health`, async () => {
        await new Promise<void>((resolve) => {
          answer = resolve;
        });
        return HttpResponse.json({ status: "ok" });
      }),
    );
    renderApp("/");
    expect(screen.queryByText(/Waking up the server/)).toBeNull();
    await vi.advanceTimersByTimeAsync(3100);
    expect(await screen.findByText(/Waking up the server/)).toBeInTheDocument();
    answer();
    await waitFor(() => expect(screen.queryByText(/Waking up the server/)).toBeNull());
  });

  it("stays hidden when the server answers quickly with an error", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    server.use(http.get(`${API_BASE_URL}/health`, () => HttpResponse.json({}, { status: 500 })));
    renderApp("/");
    await vi.advanceTimersByTimeAsync(3100);
    expect(screen.queryByText(/Waking up the server/)).toBeNull();
  });

  it("gives up after 90 s if the server never answers", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    server.use(http.get(`${API_BASE_URL}/health`, () => new Promise<never>(() => {})));
    renderApp("/");
    await vi.advanceTimersByTimeAsync(3100);
    expect(await screen.findByText(/Waking up the server/)).toBeInTheDocument();
    await vi.advanceTimersByTimeAsync(90_000);
    await waitFor(() => expect(screen.queryByText(/Waking up the server/)).toBeNull());
  });

  it("shows nothing after the page is closed early", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    server.use(http.get(`${API_BASE_URL}/health`, () => new Promise<never>(() => {})));
    const { unmount } = renderApp("/");
    unmount();
    await vi.advanceTimersByTimeAsync(3100);
    expect(screen.queryByText(/Waking up the server/)).toBeNull();
  });
});
