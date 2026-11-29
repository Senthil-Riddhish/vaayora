import { createRequire } from "node:module";

import { expect, type Page } from "@playwright/test";

const axePath = createRequire(import.meta.url).resolve("axe-core/axe.min.js");

interface AxeResult {
  violations: { id: string; nodes: { target: unknown[]; failureSummary?: string }[] }[];
}

/** WCAG 2.2 A/AA rules from axe-core: the page must have no violations. */
export async function expectAccessible(page: Page, label: string) {
  // Colours mid-transition (e.g. a just-clicked toggle) would be measured wrongly: settle first.
  // Endless ones (loading placeholders that pulse) are left alone.
  await page.evaluate(() =>
    Promise.all(
      document
        .getAnimations()
        .filter((a) => a.effect?.getComputedTiming().iterations !== Infinity)
        .map((a) => a.finished),
    ),
  );
  await page.addScriptTag({ path: axePath });
  const violations = await page.evaluate(async () => {
    const axe = (window as unknown as { axe: { run: (...args: unknown[]) => Promise<AxeResult> } })
      .axe;
    const result = await axe.run(document, {
      runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] },
    });
    return result.violations.map(
      (v) =>
        `${v.id}: ${v.nodes
          .map(
            (n) => `${JSON.stringify(n.target)} ${(n.failureSummary ?? "").replace(/\s+/g, " ")}`,
          )
          .join(" | ")}`,
    );
  });
  expect(violations, `axe on ${label}`).toEqual([]);
}

/** Nothing wider than the screen (WCAG 1.4.10 reflow at 320 px). */
export async function expectNoSidewaysScroll(page: Page, label: string) {
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow, `horizontal overflow on ${label}`).toBeLessThanOrEqual(0);
}

export async function checkPage(page: Page, label: string) {
  await expectAccessible(page, label);
  await expectNoSidewaysScroll(page, label);
}

/** Go to a main section the way a person would: top tabs on desktop, the menu on a phone. */
export async function openSection(page: Page, name: string | RegExp) {
  const link = page.getByRole("link", { name, exact: typeof name === "string" }).first();
  if (!(await link.isVisible())) {
    await page.getByRole("button", { name: /^(Menu|मेन्यू)$/ }).click();
  }
  await page
    .getByRole("link", { name, exact: typeof name === "string" })
    .filter({ visible: true })
    .first()
    .click();
}
