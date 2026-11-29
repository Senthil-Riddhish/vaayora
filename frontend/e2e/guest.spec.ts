import { expect, test } from "@playwright/test";

import { checkPage, openSection } from "./checks";
import { installFakeBackend } from "./fakeBackend";

test.describe("Guest journey", () => {
  test.beforeEach(async ({ page }) => {
    await installFakeBackend(page);
  });

  test("dashboard, place search, forecast table, chat and sign-in prompts", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(page.getByRole("region", { name: /Air now · New Delhi/ })).toBeVisible();
    await checkPage(page, "dashboard");

    // Search a place with the keyboard.
    const where = page.getByRole("combobox", { name: /Where/ });
    await where.fill("Mum");
    await expect(page.getByRole("option", { name: /Mumbai/ })).toBeVisible();
    await where.press("ArrowDown");
    await where.press("Enter");
    await expect(page.getByRole("region", { name: /Air now · Mumbai/ })).toBeVisible();

    // Air around you: the summary in words, the 3D map, the time slider and a table.
    const map = page.getByRole("region", { name: "Air around you" });
    await map.scrollIntoViewIfNeeded();
    await expect(map.getByText(/^Air looks worst to the north-east/).first()).toBeVisible();
    await expect(map.getByRole("group", { name: /Map of the air around/ })).toBeVisible();
    await map.getByRole("slider", { name: /Time/ }).focus();
    await page.keyboard.press("End");
    await expect(map.getByRole("button", { name: "Back to now" })).toBeVisible();
    await map.getByRole("button", { name: "Flat" }).click();
    await checkPage(page, "dashboard with the air map");
    await map.getByRole("button", { name: "Table" }).click();
    await expect(map.getByRole("table")).toBeVisible();

    // Forecast as a table.
    await page.getByRole("button", { name: "Table" }).first().click();
    await expect(page.getByRole("table").first()).toBeVisible();

    // Chat: a suggested question gets an answer with its source.
    await openSection(page, "Chat");
    await expect(page.getByRole("heading", { level: 1, name: "Ask Vaayora" })).toBeVisible();
    await checkPage(page, "chat");
    await page.getByRole("button", { name: "How is the air right now?" }).click();
    const conversation = page.getByRole("region", { name: "Conversation" });
    await expect(conversation.getByText("Answer to: How is the air right now?")).toBeVisible();
    await expect(conversation.getByText(/^Source: Open-Meteo/)).toBeVisible();

    // Family and Impact ask guests to sign in; the purifier calculator stays public.
    await page.goto("/family");
    await expect(page.getByText(/Sign in to add your family/)).toBeVisible();
    await checkPage(page, "family (guest)");
    await page.goto("/impact");
    await page.getByRole("button", { name: "Calculate" }).click();
    await expect(page.getByText(/About 24 minutes/)).toBeVisible();
    await checkPage(page, "impact (guest)");
  });

  test("everything switches to Hindi and stays Hindi", async ({ page }) => {
    await page.goto("/");
    await page
      .getByRole("group", { name: "Language" })
      .first()
      .getByRole("button", { name: "हिन्दी" })
      .click();
    await expect(page.locator("html")).toHaveAttribute("lang", "hi");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(/[\u0900-\u097F]/);
    await checkPage(page, "dashboard (hi)");
    await page.reload();
    await expect(page.locator("html")).toHaveAttribute("lang", "hi");
    await page.goto("/chat");
    await expect(page.getByRole("heading", { level: 1, name: "वायोरा से पूछें" })).toBeVisible();
    await checkPage(page, "chat (hi)");
  });
});
