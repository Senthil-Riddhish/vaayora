import { expect, test } from "@playwright/test";

import { checkPage, openSection } from "./checks";
import { installFakeBackend } from "./fakeBackend";

test.describe("New account", () => {
  test("setup: consent, home area, two people, then family plans", async ({ page }) => {
    const backend = await installFakeBackend(page, { newAccount: true });
    await page.goto("/");
    await page.getByRole("link", { name: "Set up your family" }).click();
    await expect(page.getByRole("heading", { level: 1, name: /Set up Vaayora/ })).toBeVisible();
    await checkPage(page, "onboarding: consent");

    // Consent: the required box must be ticked.
    await page.getByRole("button", { name: "Continue" }).click();
    await expect(page.getByText("Please tick the first box to continue.")).toBeVisible();
    await page.getByRole("checkbox", { name: /store my family's profile/ }).check();
    await page.getByRole("button", { name: "Continue" }).click();

    // Home area.
    await expect(page.getByRole("heading", { name: "Where do you live?" })).toBeVisible();
    const where = page.getByRole("combobox", { name: /Where/ });
    await where.fill("Mum");
    await page.getByRole("option", { name: /Mumbai/ }).click();
    await checkPage(page, "onboarding: home");
    await page.getByRole("button", { name: "Continue" }).click();

    // People.
    await expect(page.getByRole("heading", { name: "Who is in your family?" })).toBeVisible();
    for (const name of ["Dad", "Asha"]) {
      await page
        .getByRole("button", { name: /Add (member|a family member)/ })
        .first()
        .click();
      const dialog = page.getByRole("dialog");
      await dialog.getByLabel("Nickname").fill(name);
      await dialog.getByRole("button", { name: "Save" }).click();
      await expect(dialog).toBeHidden();
    }
    await checkPage(page, "onboarding: people");
    await page.getByRole("button", { name: "Finish" }).click();

    await expect(page.getByRole("region", { name: "Today for your family" })).toBeVisible();
    expect(backend.state.members.map((m) => m.nickname)).toEqual(["Dad", "Asha"]);
    expect(backend.state.home?.label).toBe("Mumbai");
  });
});

test.describe("Signed-in day", () => {
  test("family plans, a full plan, impact, chat history", async ({ page }) => {
    await installFakeBackend(page, { signedIn: true });
    await page.goto("/");
    const plans = page.getByRole("region", { name: "Today for your family" });
    await expect(plans.getByRole("article", { name: "Dad" })).toBeVisible();
    await checkPage(page, "dashboard (signed in)");

    // Full plan with the hourly risk as a table.
    await plans.getByRole("link", { name: "Full plan for Dad" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Dad's plan" })).toBeVisible();
    await expect(page.getByText(/General guidance, not medical advice/)).toBeVisible();
    await page.getByRole("button", { name: "Table" }).click();
    await expect(page.getByRole("table", { name: "Dad's risk for each hour" })).toBeVisible();
    await checkPage(page, "member plan");

    // Impact: mark an option as done; the monthly total follows.
    await openSection(page, "Impact");
    const card = page.getByRole("article", { name: "Dad" });
    const metro = card.getByRole("button", { name: "Mark as done today: Take the metro, Dad" });
    await metro.click();
    await expect(card.getByRole("button", { name: "Done today: Take the metro" })).toBeFocused();
    await expect(page.getByText(/1 action · about 2\.6 kg CO₂ saved/)).toBeVisible();
    await checkPage(page, "impact");

    // Chat: today's conversation survives leaving and coming back.
    await openSection(page, "Chat");
    await expect(page.getByText(/Today's chat is saved to your account/)).toBeVisible();
    const input = page.getByRole("textbox", { name: "Your question" });
    await input.fill("Can Dad go for a walk this evening?");
    await input.press("Enter");
    const conversation = page.getByRole("region", { name: "Conversation" });
    await expect(
      conversation.getByText("Answer to: Can Dad go for a walk this evening?"),
    ).toBeVisible();
    await checkPage(page, "chat (signed in)");
    await openSection(page, "Family");
    await expect(page.getByRole("heading", { level: 1, name: "Your family" })).toBeVisible();
    await openSection(page, "Chat");
    await expect(
      page
        .getByRole("region", { name: "Conversation" })
        .getByText("Answer to: Can Dad go for a walk this evening?"),
    ).toBeVisible();
    await page.reload();
    await expect(
      page
        .getByRole("region", { name: "Conversation" })
        .getByText("Answer to: Can Dad go for a walk this evening?"),
    ).toBeVisible();
    await page.getByRole("button", { name: "Clear chat" }).click();
    await expect(page.getByRole("heading", { name: "Try asking" })).toBeVisible();
  });

  test("delete account needs the password", async ({ page }) => {
    const backend = await installFakeBackend(page, { signedIn: true });
    await page.goto("/settings");
    await expect(page.getByText(/Questions about your data:/)).toBeVisible();
    await checkPage(page, "settings");
    await page.getByRole("button", { name: "Delete my account" }).click();
    const dialog = page.getByRole("dialog", { name: "Delete your account?" });
    await dialog.getByLabel("Type DELETE to confirm").fill("DELETE");
    await dialog.getByLabel("Your password").fill("wrong-password");
    await dialog.getByRole("button", { name: "Delete everything" }).click();
    await expect(dialog.getByText(/That password isn't right/)).toBeVisible();
    const password = dialog.getByLabel("Your password");
    await expect(password).toBeFocused();
    await expect(password).toHaveAttribute("aria-invalid", "true");
    const describedBy = (await password.getAttribute("aria-describedby")) ?? "";
    await expect(page.locator(`[id="${describedBy}"]`)).toContainText("That password isn't right");
    expect(backend.state.deleted).toBe(false);
    await checkPage(page, "delete dialog");

    await dialog.getByLabel("Your password").fill(backend.password);
    await dialog.getByRole("button", { name: "Delete everything" }).click();
    await expect(page).toHaveURL(/\/$/);
    expect(backend.state.deleted).toBe(true);
  });
});

test.describe("Settings in Hindi", () => {
  test("settings and the delete dialog, with an error, in Hindi", async ({ page }) => {
    const backend = await installFakeBackend(page, { signedIn: true });
    await page.goto("/settings");
    await page
      .getByRole("group", { name: "Language" })
      .first()
      .getByRole("button", { name: "हिन्दी" })
      .click();
    await expect(page.locator("html")).toHaveAttribute("lang", "hi");
    await checkPage(page, "settings (hi)");
    await page.getByRole("button", { name: "मेरा खाता हटाएँ" }).click();
    const dialog = page.getByRole("dialog", { name: "अपना खाता हटाएँ?" });
    await dialog.getByLabel("पुष्टि के लिए DELETE लिखें").fill("DELETE");
    await dialog.getByLabel("आपका पासवर्ड").fill("wrong-password");
    await dialog.getByRole("button", { name: "सब कुछ हटाएँ" }).click();
    await expect(dialog.getByText("यह पासवर्ड सही नहीं है। फिर कोशिश करें।")).toBeVisible();
    await expect(dialog.getByLabel("आपका पासवर्ड")).toBeFocused();
    await checkPage(page, "delete dialog (hi)");
    expect(backend.state.deleted).toBe(false);
  });
});

test.describe("When things go wrong", () => {
  test("API down: plain errors with Try again", async ({ page }) => {
    await installFakeBackend(page, { apiDown: true });
    await page.goto("/");
    await expect(page.getByRole("alert").first()).toBeVisible();
    await expect(page.getByRole("button", { name: "Try again" }).first()).toBeVisible();
    await checkPage(page, "dashboard (API down)");
  });

  test("a sleeping server gets a waking-up notice", async ({ page }) => {
    await installFakeBackend(page, { healthDelayMs: 5000 });
    await page.goto("/");
    await expect(page.getByText(/Waking up the server/)).toBeVisible({ timeout: 6000 });
    await expect(page.getByText(/Waking up the server/)).toBeHidden({ timeout: 8000 });
  });
});
