import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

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
