import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import i18n from "../../i18n";
import { API_BASE_URL } from "../../lib/api";
import { familyStore, makeMember } from "../../test/familyFixtures";
import { planStore } from "../../test/planFixtures";
import { server } from "../../test/server";
import { authState, axeViolations, renderApp } from "../../test/utils";

const signedIn = () => authState("signedIn");
const DAD_ID = "aaaaaaaa-0000-4000-8000-000000000001";
const lastRequest = (method: string, path: string) =>
  [...familyStore.requests].reverse().find((r) => r.method === method && r.path === path);

describe("Dashboard: today for your family", () => {
  it("shows a short plan per person, linking to the full plan", async () => {
    const user = userEvent.setup();
    const { router } = renderApp("/", signedIn());
    const section = await screen.findByRole("region", { name: "Today for your family" });
    const card = await within(section).findByRole("article", { name: "Dad" });
    expect(within(card).getByText("Very high risk")).toBeInTheDocument();
    expect(
      within(card).getByText("Even at the best time, keep it short and light"),
    ).toBeInTheDocument();
    expect(within(card).getByText(/^Best time out: /)).toBeInTheDocument();
    expect(within(card).getByText("Wear a well-fitted N95 outdoors")).toBeInTheDocument();
    expect(within(card).getByText(/ask your doctor first/)).toBeInTheDocument();
    expect(within(section).getByText(/General guidance, not medical advice/)).toBeInTheDocument();
    expect(within(section).getByText(/Open-Meteo, updated/)).toBeInTheDocument();

    await user.click(within(card).getByRole("link", { name: "Full plan for Dad" }));
    expect(router.state.location.pathname).toBe(`/family/${DAD_ID}/plan`);
  });

  it("follows the Today / Tomorrow switch", async () => {
    const user = userEvent.setup();
    renderApp("/", signedIn());
    await screen.findByRole("region", { name: "Today for your family" });
    await user.click(screen.getByRole("button", { name: "Tomorrow" }));
    expect(
      await screen.findByRole("region", { name: "Tomorrow for your family" }),
    ).toBeInTheDocument();
    expect(lastRequest("GET", "/plans")).toBeDefined();
  });

  it("asks for a home area when none is saved", async () => {
    familyStore.home = null;
    renderApp("/", signedIn());
    const section = await screen.findByRole("region", { name: "Today for your family" });
    expect(within(section).getByText(/Set your home area to get a daily plan/)).toBeInTheDocument();
    expect(within(section).getByRole("link", { name: "Set home area" })).toHaveAttribute(
      "href",
      "/settings",
    );
    expect(lastRequest("GET", "/plans")).toBeUndefined();
  });

  it("stays hidden without family members", async () => {
    familyStore.members = [];
    renderApp("/", signedIn());
    await screen.findByRole("heading", { level: 1, name: /Good/ });
    expect(screen.queryByRole("region", { name: "Today for your family" })).toBeNull();
  });

  it("is not shown to guests", async () => {
    renderApp("/");
    await screen.findByRole("heading", { level: 1 });
    expect(screen.queryByRole("region", { name: "Today for your family" })).toBeNull();
  });
});

describe("Member plan page", () => {
  it("shows advice, home tips, exposure avoided and the disclaimer without axe violations", async () => {
    const { container } = renderApp(`/family/${DAD_ID}/plan`, signedIn());
    expect(
      await screen.findByRole("heading", { level: 1, name: "Dad's plan" }),
    ).toBeInTheDocument();
    await screen.findByRole("region", { name: /^(Their day|उनका दिन)$/ }, { timeout: 4000 });
    const todo = screen.getByRole("region", { name: "What to do" });
    expect(
      within(todo).getByText("Cloth and surgical masks block little of the fine smoke."),
    ).toBeInTheDocument();
    expect(within(todo).getByText(/pick quieter roads/)).toBeInTheDocument();
    const home = screen.getByRole("region", { name: "At home" });
    expect(within(home).getByText(/^Keep windows shut during the worst hours/)).toBeInTheDocument();
    expect(within(home).getByText(/^Run an air purifier/)).toBeInTheDocument();
    expect(screen.getByText(/about 60% less fine smoke/)).toBeInTheDocument();
    expect(screen.getByText("Lower-emission choice: Take the metro")).toBeInTheDocument();
    expect(screen.getByText(/General guidance, not medical advice/)).toBeInTheDocument();
    expect(
      screen.getByText(/^Highest risk today: Very high risk\. Worst air .+\. Best time out .+\.$/),
    ).toBeInTheDocument();
    expect(screen.getByText(/Wear it only if you can breathe comfortably/)).toBeInTheDocument();
    expect(screen.getByText("Taller, darker bars mean higher risk.")).toBeInTheDocument();
    expect(await axeViolations(container)).toEqual([]);
  });

  it("has a table view of the hourly risk", async () => {
    const user = userEvent.setup();
    renderApp(`/family/${DAD_ID}/plan`, signedIn());
    await screen.findByRole("heading", { level: 1, name: "Dad's plan" });
    await screen.findByRole("region", { name: /^(Their day|उनका दिन)$/ }, { timeout: 4000 });
    await user.click(screen.getByRole("button", { name: "Table" }));
    const table = screen.getByRole("table", { name: "Dad's risk for each hour" });
    expect(within(table).getAllByRole("row")).toHaveLength(19); // header + 18 hours
    expect(within(table).getAllByText("High risk")).toHaveLength(2);
  });

  it("switches to tomorrow", async () => {
    const user = userEvent.setup();
    renderApp(`/family/${DAD_ID}/plan`, signedIn());
    await screen.findByRole("heading", { level: 1, name: "Dad's plan" });
    await screen.findByRole("region", { name: /^(Their day|उनका दिन)$/ }, { timeout: 4000 });
    await user.click(screen.getByRole("button", { name: "Tomorrow" }));
    expect(await screen.findByText(/^Highest risk tomorrow: Very high risk\./)).toBeInTheDocument();
    // The page keeps its heading while the other day loads.
    expect(screen.getByRole("heading", { level: 1, name: "Dad's plan" })).toBeInTheDocument();
  });

  it("explains a child's mask advice and missing exposure data", async () => {
    planStore.overrides = { mask: "not_for_age", mask_upgrade: false, exposure: null, notes: [] };
    renderApp(`/family/${DAD_ID}/plan`, signedIn());
    expect(
      await screen.findByText("Masks aren't advised under 6: keep outdoor time short instead"),
    ).toBeInTheDocument();
    expect(screen.getByText(/Nothing to compare yet/)).toBeInTheDocument();
  });

  it("explains an unknown member", async () => {
    renderApp("/family/00000000-0000-4000-8000-000000000000/plan", signedIn());
    expect(await screen.findByText("This family member was not found.")).toBeInTheDocument();
  });

  it("asks guests to sign in", async () => {
    renderApp(`/family/${DAD_ID}/plan`);
    expect(await screen.findByText(/Sign in to add your family/)).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "Daily plan" })).toBeInTheDocument();
  });

  it("is written in Hindi when Hindi is chosen", async () => {
    await i18n.changeLanguage("hi");
    renderApp(`/family/${DAD_ID}/plan`, signedIn());
    expect(
      await screen.findByRole("heading", { level: 1, name: "Dad की योजना" }),
    ).toBeInTheDocument();
    await screen.findByRole("region", { name: /^(Their day|उनका दिन)$/ }, { timeout: 4000 });
    expect(screen.getByText(/डॉक्टरी सलाह नहीं/)).toBeInTheDocument();
    await i18n.changeLanguage("en");
  });
});

describe("Impact page", () => {
  it("marks an option as done; the browser sends no numbers", async () => {
    familyStore.members = [makeMember({ commute_mode: "car", commute_minutes: 60 })];
    const user = userEvent.setup();
    const { container } = renderApp("/impact", signedIn());
    const card = await screen.findByRole("article", { name: "Dad" });
    expect(within(card).getByText("Car, about 20 km a day")).toBeInTheDocument();
    expect(within(card).getByText("About 0.69 kg CO₂ saved a day")).toBeInTheDocument();
    expect(await screen.findByText(/Mark an option as done to start/)).toBeInTheDocument();
    expect(await axeViolations(container)).toEqual([]);

    const button = within(card).getByRole("button", {
      name: "Mark as done today: Take the metro, Dad",
    });
    await user.click(button);
    expect(await within(card).findByText("Done today")).toBeInTheDocument();
    // Same button, now marked done: keyboard focus stays where it was.
    expect(button).toHaveAccessibleName("Done today: Take the metro");
    expect(button).toHaveAttribute("aria-disabled", "true");
    expect(button).toHaveFocus();
    expect(within(card).getByRole("status")).toHaveTextContent("Saved: about 0.69 kg CO₂ today.");
    expect(await screen.findByText("1 action · about 0.7 kg CO₂ saved")).toBeInTheDocument();
    const sent = lastRequest("POST", "/impact/actions")?.body as Record<string, unknown>;
    expect(Object.keys(sent).sort()).toEqual(["local_date", "member_id", "option"]);
  });

  it("explains a rejected action in plain words", async () => {
    familyStore.members = [makeMember({ commute_mode: "car", commute_minutes: 60 })];
    familyStore.failNext = {
      method: "POST",
      path: "/impact/actions",
      code: "already_done",
      status: 409,
    };
    const user = userEvent.setup();
    renderApp("/impact", signedIn());
    const card = await screen.findByRole("article", { name: "Dad" });
    await user.click(within(card).getByRole("button", { name: /Take the bus/ }));
    expect(await within(card).findByRole("status")).toHaveTextContent(
      "You've already marked this as done today.",
    );
  });

  it("has nothing to switch for walkers", async () => {
    renderApp("/impact", signedIn());
    const card = await screen.findByRole("article", { name: "Dad" });
    expect(
      within(card).getByText("Already low-emission travel. Nothing to change."),
    ).toBeInTheDocument();
  });
});

describe("Purifier calculator", () => {
  it("is public and calculates with presets", async () => {
    const user = userEvent.setup();
    const asked = new URLSearchParams();
    server.use(
      http.get(`${API_BASE_URL}/purifier`, ({ request }) => {
        new URL(request.url).searchParams.forEach((value, key) => asked.set(key, value));
        return HttpResponse.json({
          room_m2: 25,
          height_m: 2.8,
          cadr_m3h: 150,
          volume_m3: 70,
          air_changes_per_hour: 2.1,
          minutes_to_clean: 65,
          rating: "undersized",
        });
      }),
    );
    const { container } = renderApp("/impact");
    const calc = await screen.findByRole("region", { name: "Air purifier calculator" });
    await user.click(within(calc).getByRole("radio", { name: "Large (25 m²)" }));
    await user.click(within(calc).getByRole("radio", { name: "Small (150 m³/h)" }));
    await user.click(within(calc).getByRole("button", { name: "Calculate" }));
    expect(
      await within(calc).findByText("About 65 minutes to remove most fine particles (90%)."),
    ).toBeInTheDocument();
    expect(within(calc).getByText(/Too small for this room/)).toBeInTheDocument();
    expect(asked.get("room_m2")).toBe("25");
    expect(asked.get("cadr_m3h")).toBe("150");
    expect(await axeViolations(container)).toEqual([]);
  });

  it("checks custom numbers and accepts Hindi digits", async () => {
    const user = userEvent.setup();
    renderApp("/impact");
    const calc = await screen.findByRole("region", { name: "Air purifier calculator" });
    const customs = within(calc).getAllByRole("radio", { name: "Other" });
    await user.click(customs[0] as HTMLElement);
    const area = within(calc).getByLabelText("Room floor area (m²)");
    await user.type(area, "1");
    await user.click(within(calc).getByRole("button", { name: "Calculate" }));
    expect(within(calc).getByText("Enter a floor area from 3 to 200 m².")).toBeInTheDocument();
    expect(area).toHaveFocus();
    await user.clear(area);
    await user.type(area, "१२");
    await user.click(within(calc).getByRole("button", { name: "Calculate" }));
    expect(await within(calc).findByText(/About 24 minutes/)).toBeInTheDocument();
  });
});
