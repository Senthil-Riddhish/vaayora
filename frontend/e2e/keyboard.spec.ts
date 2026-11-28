import { expect, test, type Page } from "@playwright/test";

import { installFakeBackend } from "./fakeBackend";

/** Press Tab until the target is focused (fails after `limit` presses). */
async function tabTo(page: Page, name: string | RegExp, limit = 40) {
  for (let i = 0; i < limit; i++) {
    await page.keyboard.press("Tab");
    const focused = await page.evaluate(() => {
      const el = document.activeElement as HTMLElement | null;
      return el ? (el.getAttribute("aria-label") ?? el.innerText ?? "").trim() : "";
    });
    if (typeof name === "string" ? focused === name : name.test(focused)) return;
  }
  throw new Error(`Could not reach "${String(name)}" with Tab`);
}

test.describe("Keyboard only", () => {
  test("skip link, a chat question and back", async ({ page }) => {
    await installFakeBackend(page);
    await page.goto("/chat");
    await expect(page.getByRole("heading", { level: 1, name: "Ask Vaayora" })).toBeVisible();

    await page.keyboard.press("Tab");
    await expect(page.getByRole("link", { name: "Skip to main content" })).toBeFocused();
    await page.keyboard.press("Enter");

    await tabTo(page, "How is the air right now?");
    await page.keyboard.press("Enter");
    const conversation = page.getByRole("region", { name: "Conversation" });
    await expect(conversation.getByText("Answer to: How is the air right now?")).toBeVisible();
    // Focus stays in the question box, ready for the next question.
    await expect(page.getByRole("textbox", { name: "Your question" })).toBeFocused();
    await page.keyboard.type("And tomorrow?");
    await page.keyboard.press("Enter");
    await expect(conversation.getByText("Answer to: And tomorrow?")).toBeVisible();
  });

  test("dialogs keep focus inside and give it back", async ({ page }) => {
    await installFakeBackend(page, { signedIn: true });
    await page.goto("/settings");
    const opener = page.getByRole("button", { name: "Delete my account" });
    await expect(opener).toBeVisible();
    await tabTo(page, "Delete my account", 80);
    await page.keyboard.press("Enter");
    const dialog = page.getByRole("dialog", { name: "Delete your account?" });
    await expect(dialog.getByLabel("Type DELETE to confirm")).toBeFocused();
    // Tab may step out to the browser's own toolbar (activeElement = body), but never onto
    // the page behind the modal dialog.
    for (let i = 0; i < 8; i++) {
      await page.keyboard.press("Tab");
      const where = await dialog.evaluate((d) =>
        d.contains(document.activeElement)
          ? "dialog"
          : document.activeElement === document.body
            ? "browser"
            : "page",
      );
      expect(where).not.toBe("page");
    }
    await page.keyboard.press("Escape");
    await expect(dialog).toBeHidden();
    await expect(opener).toBeFocused();
  });
});
