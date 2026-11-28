import { expect, test } from "@playwright/test";

import { checkPage, openSection } from "./checks";
import { installFakeBackend, STORY } from "./fakeBackend";

const DAD_PLAN = "/family/aaaaaaaa-0000-4000-8000-000000000001/plan";

test.describe("Personal plan", () => {
  test("their day, AI explanation, next days, in English and Hindi", async ({ page }) => {
    const backend = await installFakeBackend(page, { signedIn: true });
    await page.goto(DAD_PLAN);
    await expect(page.getByRole("heading", { level: 1, name: "Dad's plan" })).toBeVisible();

    await expect(page.getByText(STORY.en)).toBeVisible();
    await expect(page.getByText("Written by AI from Vaayora's data").first()).toBeVisible();
    const day = page.getByRole("region", { name: "Their day" });
    await expect(day.getByRole("heading", { name: "Walk" })).toBeVisible();
    await expect(day.getByText(/^Move it to .+ and keep it short$/)).toBeVisible();
    await expect(page.getByText(/has their reliever inhaler/)).toBeVisible();
    await expect(page.getByRole("region", { name: "Next few days" })).toBeVisible();
    await page.getByRole("region", { name: "Mask" }).getByText("Why?").click();
    await checkPage(page, "personal plan");

    await page
      .getByRole("group", { name: "Language" })
      .first()
      .getByRole("button", { name: "हिन्दी" })
      .click();
    await expect(page.getByText(STORY.hi)).toBeVisible();
    await expect(page.getByRole("region", { name: "उनका दिन" })).toBeVisible();
    await checkPage(page, "personal plan (hi)");
    expect(backend.state.storyLanguages).toEqual(["en", "hi"]);
  });

  test("the AI being busy leaves the plan's own words", async ({ page }) => {
    await installFakeBackend(page, { signedIn: true, aiDown: true });
    await page.goto(DAD_PLAN);
    await expect(page.getByText(/^Very high risk for Dad today\./)).toBeVisible();
    await expect(page.getByText("Written by AI from Vaayora's data")).toHaveCount(0);
    await checkPage(page, "personal plan (AI busy)");
  });

  test("turning AI explanations off in Settings", async ({ page }) => {
    const backend = await installFakeBackend(page, { signedIn: true });
    await page.goto("/settings");
    await page.getByRole("switch", { name: /plain words \(AI\)/ }).click();
    await expect(page.getByText("AI explanations turned off and deleted.")).toBeVisible();
    await openSection(page, "Family");
    await page.goto(DAD_PLAN);
    await expect(page.getByText(/^Very high risk for Dad today\./)).toBeVisible();
    await expect(page.getByText(STORY.en)).toHaveCount(0);
    expect(backend.state.storyLanguages).toEqual([]);
  });
});
