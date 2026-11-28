import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import i18n from "../../i18n";
import type { RoutineAdvice } from "../../lib/api";
import { familyStore, makeMember } from "../../test/familyFixtures";
import { planStore } from "../../test/planFixtures";
import { authState, axeViolations, renderApp } from "../../test/utils";

/** The i-th element, or a clear failure (instead of a non-null assertion). */
function nth<T>(list: T[], i: number): T {
  const item = list[i];
  if (item === undefined) throw new Error(`no item ${i}`);
  return item;
}

const signedIn = () => authState("signedIn");
const DAD_ID = "aaaaaaaa-0000-4000-8000-000000000001";
const AT = (hourIst: number, minute = 0) =>
  new Date(Date.UTC(2026, 10, 28, hourIst - 6, 30 + minute)).toISOString().replace(".000", "");

const WALK: RoutineAdvice = {
  kind: "walk",
  start: AT(6),
  end: AT(6, 45),
  minutes: 45,
  effort: "moderate",
  risk: "very_high",
  action: "move",
  move_to: { start: AT(15), end: AT(15, 45), mean_aqi: 180, category: "moderate" },
  move_to_risk: "moderate",
  keep_short: false,
  travel_mask: null,
};
const OFFICE: RoutineAdvice = {
  kind: "office",
  start: AT(9),
  end: AT(17),
  minutes: 480,
  effort: "light",
  risk: "very_high",
  action: "fixed",
  move_to: null,
  move_to_risk: null,
  keep_short: false,
  travel_mask: null,
};

async function openPlan() {
  const view = renderApp(`/family/${DAD_ID}/plan`, signedIn());
  await screen.findByRole("heading", { level: 1, name: "Dad's plan" });
  // The plan appears once the AI explanation has arrived (or after a short wait for it).
  await screen.findByRole("region", { name: "Their day" }, { timeout: 4000 });
  return view;
}

describe("Personal plan page", () => {
  it("shows their day with what to do about each part, and stays accessible", async () => {
    familyStore.members = [
      makeMember({ reliever_inhaler: true }),
      makeMember({ id: "aaaaaaaa-0000-4000-8000-000000000002", nickname: "Asha" }),
    ];
    planStore.overrides = {
      routine: [WALK, OFFICE],
      inhaler_reminder: true,
      purifier: { minutes_to_clean: 16, rating: "good" },
    };
    const { container } = await openPlan();

    const day = screen.getByRole("region", { name: "Their day" });
    expect(within(day).getByRole("img", { name: /Dad's risk through the day/ })).toBeVisible();
    // The activity list (the timeline key is a list too).
    const activities = within(day)
      .getAllByRole("list")
      .find((list) => list.tagName === "OL");
    if (!activities) throw new Error("no activity list");
    const items = within(activities).getAllByRole("listitem");
    expect(within(nth(items, 0)).getByRole("heading", { name: "Walk" })).toBeInTheDocument();
    expect(
      within(nth(items, 0)).getByText(/^Move it to 3:00\s?pm–3:45\s?pm$/i),
    ).toBeInTheDocument();
    expect(
      within(nth(items, 1)).getByText("Indoors: keep windows shut in the worst hours"),
    ).toBeInTheDocument();

    // Inhaler line from code, written to the caregiver for someone over 60.
    expect(
      screen.getByText("Make sure Dad has their reliever inhaler, as their doctor advised."),
    ).toBeInTheDocument();
    expect(screen.getByText("If it's needed more than usual, see a doctor.")).toBeInTheDocument();
    // What the plan is based on.
    expect(screen.getByText("60+ years")).toBeInTheDocument();
    expect(screen.getByText("Reliever inhaler")).toBeInTheDocument();
    // Bedroom purifier in the At home card.
    const home = screen.getByRole("region", { name: "At home" });
    expect(within(home).getByText(/for about 16 minutes before sleep/)).toBeInTheDocument();
    // Switch to another family member.
    const switcher = screen.getByRole("navigation", { name: "Family members" });
    expect(within(switcher).getByRole("link", { name: "Dad" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(within(switcher).getByRole("link", { name: "Asha" })).toHaveAttribute(
      "href",
      "/family/aaaaaaaa-0000-4000-8000-000000000002/plan",
    );
    expect(await axeViolations(container)).toEqual([]);
  });

  it("invites adding a usual day when there is none", async () => {
    await openPlan();
    const day = screen.getByRole("region", { name: "Their day" });
    expect(within(day).getByText(/to get advice for their own times/)).toBeInTheDocument();
    expect(within(day).getByRole("link", { name: "Add their usual day" })).toHaveAttribute(
      "href",
      `/family?edit=${DAD_ID}`,
    );
  });

  it("uses the AI explanations when they come, labelled, and asks in the page language", async () => {
    planStore.overrides = { routine: [WALK] };
    planStore.story = {
      source: "ai",
      story: {
        brief: "A smoggy morning for Dad, so keep the walk for the afternoon.",
        routine: ["Walk at 15:00 instead, when the air is cleaner."],
        why: { going_out: "The afternoon has the cleanest air today." },
        next_days: null,
      },
    };
    const user = userEvent.setup();
    await openPlan();
    expect(
      await screen.findByText("A smoggy morning for Dad, so keep the walk for the afternoon."),
    ).toBeInTheDocument();
    expect(screen.getAllByText("Written by AI from Vaayora's data").length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: "Turn off in Settings" })).toHaveAttribute(
      "href",
      "/settings",
    );
    expect(screen.getByText("Walk at 15:00 instead, when the air is cleaner.")).toBeInTheDocument();
    const goingOut = screen.getByRole("region", { name: "Going out" });
    await user.click(within(goingOut).getByText("Why?"));
    expect(within(goingOut).getByText("The afternoon has the cleanest air today.")).toBeVisible();
    expect(planStore.storyRequests.at(-1)).toContain("language=en");
    // The plan's own decision stays next to the AI line.
    expect(screen.getByText(/^Move it to/)).toBeInTheDocument();
  });

  it("keeps the plan's own words when the AI is unavailable or turned off", async () => {
    await openPlan();
    expect(await screen.findByText(/^Very high risk for Dad today\./)).toBeInTheDocument();
    expect(screen.queryByText("Written by AI from Vaayora's data")).toBeNull();
    const asked = planStore.storyRequests.length;
    expect(asked).toBe(1);

    familyStore.aiExplanations = false;
    planStore.storyRequests = [];
    renderApp(`/family/${DAD_ID}/plan`, signedIn());
    await screen.findAllByText(/^Very high risk for Dad today\./);
    await waitFor(() => expect(planStore.storyRequests).toEqual([]));
  });

  it("shows the next days, with later days marked less certain", async () => {
    planStore.overrides = {
      outlook: ["2026-11-28", "2026-11-29", "2026-11-30", "2026-12-01", "2026-12-02"].map(
        (date, i) => ({
          date,
          max_risk: i === 1 ? ("moderate" as const) : ("high" as const),
          max_category: "moderate" as const,
          best_window:
            i < 3
              ? {
                  start: AT(12).replace("28T", `${28 + i}T`),
                  end: AT(14).replace("28T", `${28 + i}T`),
                  mean_aqi: 120,
                  category: "moderate" as const,
                }
              : null,
          less_certain: i >= 3,
        }),
      ),
    };
    await openPlan();
    const outlook = screen.getByRole("region", { name: "Next few days" });
    const days = within(outlook).getAllByRole("listitem");
    expect(days).toHaveLength(4); // today is the page itself
    expect(within(nth(days, 0)).getByText("Sun")).toBeInTheDocument();
    expect(within(nth(days, 2)).getByText("Less certain")).toBeInTheDocument();
    expect(within(outlook).getByText(/less reliable/)).toBeInTheDocument();
  });

  it("asks for the Hindi explanation in Hindi", async () => {
    await i18n.changeLanguage("hi");
    renderApp(`/family/${DAD_ID}/plan`, signedIn());
    await screen.findByRole("heading", { level: 1, name: "Dad की योजना" });
    await screen.findByRole("region", { name: /^(Their day|उनका दिन)$/ }, { timeout: 4000 });
    await waitFor(() => expect(planStore.storyRequests.at(-1)).toContain("language=hi"));
    expect(screen.getByRole("region", { name: "उनका दिन" })).toBeInTheDocument();
    await i18n.changeLanguage("en");
  });

  it("never tells a child under 6 to wear a mask on the way, and keeps short moves short", async () => {
    familyStore.members = [makeMember({ age_band: "0_5", nickname: "Riya", conditions: [] })];
    planStore.overrides = {
      mask: "not_for_age",
      routine: [
        { ...OFFICE, kind: "travel_out", travel_mask: "not_for_age" },
        { ...WALK, keep_short: true, move_to_risk: "high" },
      ],
    };
    renderApp(`/family/${DAD_ID}/plan`, signedIn());
    await screen.findByRole("heading", { level: 1, name: "Riya's plan" });
    await screen.findByRole("region", { name: /^(Their day|उनका दिन)$/ }, { timeout: 4000 });
    expect(
      screen.getByText(
        "Can't be moved: no mask under 6, so keep the trip short and away from traffic",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByText(/wear a well-fitted N95 on the way/)).toBeNull();
    expect(screen.getByText(/^Move it to .+ and keep it short$/)).toBeInTheDocument();
  });

  it("labels every AI-written line and links edits to the person's own form", async () => {
    planStore.overrides = { routine: [WALK], outlook: [] };
    planStore.story = {
      source: "ai",
      story: { brief: null, routine: ["Walk at 15:00 instead."], why: {}, next_days: null },
    };
    await openPlan();
    const line = await screen.findByText("Walk at 15:00 instead.");
    expect(line.closest("p")).toHaveTextContent(/^Written by AI: Walk at 15:00 instead\.$/);
    // No AI brief: the summary says the plan comes from the rules.
    expect(screen.getByText("Based on Vaayora's rules and the forecast")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Edit Dad's details" })).toHaveAttribute(
      "href",
      `/family?edit=${DAD_ID}`,
    );
  });
});
