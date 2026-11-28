import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";

import { API_BASE_URL } from "../../lib/api";
import { familyStore, makeMember, newAccount } from "../../test/familyFixtures";
import { server } from "../../test/server";
import { authState, axeViolations, renderApp } from "../../test/utils";

// Re-entering the password before deleting the account: Supabase sign-in is faked.
const { signInWithPassword } = vi.hoisted(() => ({
  signInWithPassword: vi.fn(async ({ password }: { email: string; password: string }) =>
    password === "right-pass"
      ? { data: { session: { access_token: "test-access-token" } }, error: null }
      : {
          data: { session: null },
          error: { message: "Invalid login credentials", code: "invalid_credentials", status: 400 },
        },
  ),
}));
vi.mock("../../lib/supabase", () => ({
  getSupabase: () => Promise.resolve({ auth: { signInWithPassword } }),
  supabaseConfigured: true,
}));

/** The i-th element, or a clear failure (instead of a non-null assertion). */
function nth<T>(list: T[], i: number): T {
  const item = list[i];
  if (item === undefined) throw new Error(`no item ${i}`);
  return item;
}

const signedIn = () => authState("signedIn");
const lastRequest = (method: string, path: string) =>
  [...familyStore.requests].reverse().find((r) => r.method === method && r.path === path);

describe("Family page", () => {
  it("lists members with private health details and has no axe violations", async () => {
    const { container } = renderApp("/family", signedIn());
    const card = await screen.findByRole("article", { name: "Dad" });
    expect(within(card).getByText("60+ years")).toBeInTheDocument();
    expect(within(card).getByText("45 minutes outdoors a day")).toBeInTheDocument();
    expect(within(card).getByText("Walk, 20 minutes a day")).toBeInTheDocument();
    expect(within(card).getByText("Health details: Asthma (private)")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "1 person" })).toBeInTheDocument();
    expect(await axeViolations(container)).toEqual([]);
  });

  it("adds a member through the dialog", async () => {
    const user = userEvent.setup();
    renderApp("/family", signedIn());
    await user.click(await screen.findByRole("button", { name: "Add member" }));
    const dialog = screen.getByRole("dialog", { name: "Add a family member" });
    expect(await axeViolations(dialog)).toEqual([]);

    expect(within(dialog).getByLabelText("Nickname")).toHaveFocus();
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(within(dialog).getByText("Please enter a nickname.")).toBeInTheDocument();
    expect(within(dialog).getByLabelText("Nickname")).toHaveFocus();
    expect(lastRequest("POST", "/members")).toBeUndefined();
    const minutes = within(dialog).getByLabelText("Other time outside on a normal day (minutes)");
    await user.clear(minutes);
    await user.type(minutes, "३०"); // Hindi keyboard digits

    await user.type(within(dialog).getByLabelText("Nickname"), "  Anu ");
    await user.click(within(dialog).getByRole("radio", { name: "6–12 years" }));
    await user.click(within(dialog).getByRole("radio", { name: "Bus" }));
    // A child can't be marked pregnant, so the option is not offered.
    expect(within(dialog).queryByRole("checkbox", { name: "Pregnant" })).toBeNull();
    await user.click(within(dialog).getByRole("checkbox", { name: /Nose or eye allergies/ }));
    await user.click(within(dialog).getByRole("button", { name: "Save" }));

    expect(await screen.findByRole("article", { name: "Anu" })).toBeInTheDocument();
    expect(lastRequest("POST", "/members")?.body).toEqual({
      nickname: "Anu",
      age_band: "6_12",
      commute_mode: "bus",
      commute_minutes: 0,
      outdoor_minutes: 30,
      mask_type: "none",
      routine: [],
      sleeps_in_purifier_room: false,
      conditions: ["allergies"],
      reliever_inhaler: false,
      breathless_easily: false,
    });
    expect(screen.getByRole("status")).toHaveTextContent("Anu was added.");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("never sends health data without health consent", async () => {
    familyStore.consent = { health: false, current: true };
    familyStore.members = [makeMember({ conditions: [] })];
    const user = userEvent.setup();
    renderApp("/family", signedIn());
    await user.click(await screen.findByRole("button", { name: "Edit Dad" }));
    const dialog = screen.getByRole("dialog", { name: "Edit Dad" });
    expect(within(dialog).queryByRole("group", { name: /Health conditions/ })).toBeNull();
    expect(within(dialog).getByText(/turn on health details in Settings/)).toBeInTheDocument();
    await user.click(within(dialog).getByRole("radio", { name: "Surgical / disposable mask" }));
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(lastRequest("PATCH", `/members/${makeMember().id}`)).toBeDefined());
    const body = lastRequest("PATCH", `/members/${makeMember().id}`)?.body as Record<
      string,
      unknown
    >;
    expect(body).not.toHaveProperty("conditions");
    expect(body.mask_type).toBe("surgical");
  });

  it("removes a member only after confirming", async () => {
    const user = userEvent.setup();
    renderApp("/family", signedIn());
    await user.click(await screen.findByRole("button", { name: "Remove Dad" }));
    const dialog = screen.getByRole("dialog", { name: "Remove Dad?" });
    expect(dialog).toHaveAccessibleDescription(/including any health information/);
    expect(within(dialog).getByRole("button", { name: "Cancel" })).toHaveFocus();
    await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(screen.getByRole("article", { name: "Dad" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Remove Dad" })).toHaveFocus();

    await user.click(screen.getByRole("button", { name: "Remove Dad" }));
    await user.click(
      within(screen.getByRole("dialog", { name: "Remove Dad?" })).getByRole("button", {
        name: "Remove",
      }),
    );
    expect(await screen.findByText("No family members yet")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Dad was removed.");
    expect(screen.getByRole("heading", { name: "0 people" })).toHaveFocus();
  });

  it("explains API errors in plain words", async () => {
    familyStore.failNext = { method: "POST", path: "/members", code: "member_limit", status: 409 };
    const user = userEvent.setup();
    renderApp("/family", signedIn());
    await user.click(await screen.findByRole("button", { name: "Add member" }));
    const dialog = screen.getByRole("dialog");
    await user.type(within(dialog).getByLabelText("Nickname"), "Maa");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "You can add up to 10 people.",
    );
  });

  it("asks a new account to set up first", async () => {
    newAccount();
    renderApp("/family", signedIn());
    const link = await screen.findByRole("link", { name: "Set up your family" });
    expect(link).toHaveAttribute("href", "/onboarding");
  });

  it("shows a retry when the family data can't be loaded", async () => {
    server.use(
      http.get(`${API_BASE_URL}/members`, () =>
        HttpResponse.json({ error: { code: "database_unavailable" } }, { status: 503 }),
      ),
    );
    renderApp("/family", signedIn());
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Your family details can't be reached right now.",
    );
  });
});

describe("Onboarding", () => {
  it("walks a new account through consent, home area and members", async () => {
    newAccount();
    const user = userEvent.setup();
    const { router, container } = renderApp("/onboarding", signedIn());
    expect(
      await screen.findByRole("heading", { level: 2, name: "Your privacy" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Step 1 of 3")).toBeInTheDocument();
    expect(await axeViolations(container)).toEqual([]);

    await user.click(screen.getByRole("button", { name: "Continue" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Please tick the first box to continue.");
    expect(lastRequest("PUT", "/me/consent")).toBeUndefined();

    await user.click(screen.getByRole("checkbox", { name: /store my family's profile/ }));
    await user.click(screen.getByRole("button", { name: "Continue" }));
    expect(await screen.findByRole("heading", { name: "Where do you live?" })).toHaveFocus();
    expect(lastRequest("PUT", "/me/consent")?.body).toEqual({ health: false });

    expect(screen.getByText("Selected: New Delhi")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Continue" }));
    expect(
      await screen.findByRole("heading", { name: "Who is in your family?" }),
    ).toBeInTheDocument();
    // Only the ~11 km grid-cell centre is sent, never the exact default coordinates.
    expect(lastRequest("PUT", "/me/settings")?.body).toEqual({
      language: null,
      remove_purifier: false,
      home_label: "New Delhi",
      lat: 28.65,
      lon: 77.25,
    });

    await user.click(screen.getByRole("button", { name: "Finish" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Add at least one person to finish.");

    const [addFirst] = within(screen.getByRole("main")).getAllByRole("button", {
      name: "Add member",
    });
    if (!addFirst) throw new Error("no Add member button");
    await user.click(addFirst);
    const dialog = screen.getByRole("dialog");
    await user.type(within(dialog).getByLabelText("Nickname"), "Ravi");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    await screen.findByRole("article", { name: "Ravi" });
    await user.click(screen.getByRole("button", { name: "Finish" }));
    await waitFor(() => expect(router.state.location.pathname).toBe("/"));
  });

  it("resumes at the first unfinished step and can be left for later", async () => {
    familyStore.home = null;
    renderApp("/onboarding", signedIn());
    expect(await screen.findByRole("heading", { name: "Where do you live?" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Do this later" })).toHaveAttribute("href", "/");
  });

  it("asks again when the privacy terms changed", async () => {
    familyStore.consent = { health: true, current: false };
    renderApp("/onboarding", signedIn());
    expect(await screen.findByText(/privacy terms have changed/)).toBeInTheDocument();
    // Changed terms need a fresh "yes": nothing is pre-ticked.
    expect(screen.getByRole("checkbox", { name: /store my family's profile/ })).not.toBeChecked();
    expect(screen.getByRole("checkbox", { name: /health conditions/ })).not.toBeChecked();
  });

  it("shows guests a sign-in prompt", async () => {
    renderApp("/onboarding");
    await screen.findByRole("heading", { level: 1 });
    const main = screen.getByRole("main");
    expect(await within(main).findByRole("link", { name: "Sign in" })).toHaveAttribute(
      "href",
      `/login?returnTo=${encodeURIComponent("/onboarding")}`,
    );
  });
});

describe("Settings (signed in)", () => {
  it("turns health details off only after confirming", async () => {
    const user = userEvent.setup();
    const { container } = renderApp("/settings", signedIn());
    const toggle = await screen.findByRole("switch", {
      name: "Store health conditions (encrypted)",
    });
    expect(toggle).toBeChecked();
    expect(screen.getByText("Current: New Delhi")).toBeInTheDocument();
    expect(await axeViolations(container)).toEqual([]);

    await user.click(toggle);
    const dialog = screen.getByRole("dialog", { name: "Delete all health details?" });
    await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(lastRequest("PUT", "/me/consent")).toBeUndefined();

    await user.click(toggle);
    await user.click(
      within(screen.getByRole("dialog")).getByRole("button", { name: "Turn off and delete" }),
    );
    expect(await screen.findByText("Health details turned off and deleted.")).toBeInTheDocument();
    expect(lastRequest("PUT", "/me/consent")?.body).toEqual({ health: false });
    expect(screen.getByRole("switch", { name: /health conditions/ })).not.toBeChecked();
  });

  it("saves a new home area as a grid cell", async () => {
    const user = userEvent.setup();
    renderApp("/settings", signedIn());
    const input = await screen.findByRole("combobox");
    await user.type(input, "Mum");
    await user.click(await screen.findByRole("option", { name: /Mumbai/ }));
    await user.click(screen.getByRole("button", { name: "Save as home" }));
    expect(await screen.findByText("Home area saved.")).toBeInTheDocument();
    expect(lastRequest("PUT", "/me/settings")?.body).toEqual({
      language: null,
      remove_purifier: false,
      home_label: "Mumbai",
      lat: 19.05,
      lon: 72.85,
    });
    expect(screen.getByText("Current: Mumbai")).toBeInTheDocument();
  });

  it("deletes the account only after typing DELETE", async () => {
    const auth = signedIn();
    const user = userEvent.setup();
    const { router } = renderApp("/settings", auth);
    await user.click(await screen.findByRole("button", { name: "Delete my account" }));
    const dialog = screen.getByRole("dialog", { name: "Delete your account?" });
    const confirmInput = within(dialog).getByLabelText("Type DELETE to confirm");
    expect(confirmInput).toHaveFocus();
    await user.type(confirmInput, "remove");
    await user.click(within(dialog).getByRole("button", { name: "Delete everything" }));
    expect(within(dialog).getByText("Type DELETE to confirm.")).toBeInTheDocument();
    expect(confirmInput).toHaveFocus();
    expect(lastRequest("DELETE", "/me")).toBeUndefined();

    await user.clear(confirmInput);
    await user.type(confirmInput, "delete"); // any letter case
    await user.click(within(dialog).getByRole("button", { name: "Delete everything" }));
    const password = within(dialog).getByLabelText("Your password");
    expect(within(dialog).getByText("Enter your password.")).toBeInTheDocument();
    expect(password).toHaveFocus();
    expect(lastRequest("DELETE", "/me")).toBeUndefined();

    await user.type(password, "wrong-pass");
    await user.click(within(dialog).getByRole("button", { name: "Delete everything" }));
    expect(await within(dialog).findByText(/That password isn't right/)).toBeInTheDocument();
    expect(password).toHaveFocus();
    expect(lastRequest("DELETE", "/me")).toBeUndefined();

    await user.clear(password);
    await user.type(password, "right-pass");
    await user.click(within(dialog).getByRole("button", { name: "Delete everything" }));
    await waitFor(() => expect(auth.signOut).toHaveBeenCalled());
    expect(signInWithPassword).toHaveBeenLastCalledWith({
      email: "asha@example.com",
      password: "right-pass",
    });
    expect(lastRequest("DELETE", "/me")).toBeDefined();
    await waitFor(() => expect(router.state.location.pathname).toBe("/"));
  });

  it("keeps the dialog open with a clear message if deletion is incomplete", async () => {
    familyStore.failNext = {
      method: "DELETE",
      path: "/me",
      code: "account_delete_partial",
      status: 502,
    };
    const auth = signedIn();
    const user = userEvent.setup();
    renderApp("/settings", auth);
    await user.click(await screen.findByRole("button", { name: "Delete my account" }));
    const dialog = screen.getByRole("dialog");
    await user.type(within(dialog).getByLabelText("Type DELETE to confirm"), "DELETE");
    await user.type(within(dialog).getByLabelText("Your password"), "right-pass");
    await user.click(within(dialog).getByRole("button", { name: "Delete everything" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "Your data was deleted, but your sign-in could not be removed.",
    );
    expect(auth.signOut).not.toHaveBeenCalled();
  });

  async function submitDelete(passwordText = "right-pass") {
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Delete my account" }));
    const dialog = screen.getByRole("dialog", { name: "Delete your account?" });
    await user.type(within(dialog).getByLabelText("Type DELETE to confirm"), "DELETE");
    const password = within(dialog).getByLabelText("Your password");
    await user.type(password, passwordText);
    await user.click(within(dialog).getByRole("button", { name: "Delete everything" }));
    return { user, dialog, password };
  }

  it("shows a sign-in-again request on the password field and stays signed in", async () => {
    familyStore.failNext = { method: "DELETE", path: "/me", code: "reauth_required", status: 403 };
    const auth = signedIn();
    const { router } = renderApp("/settings", auth);
    const { user, dialog, password } = await submitDelete();
    expect(
      await within(dialog).findByText("Please enter your password again to delete your account."),
    ).toBeInTheDocument();
    expect(password).toHaveFocus();
    expect(password).toHaveAttribute("aria-invalid", "true");
    expect(within(dialog).queryByRole("alert")).not.toBeInTheDocument();
    expect(auth.signOut).not.toHaveBeenCalled();
    expect(router.state.location.pathname).toBe("/settings");
    // Typing again clears the error.
    await user.type(password, "x");
    expect(password).not.toHaveAttribute("aria-invalid");
  });

  it("keeps everything in place when the server fails after the password check", async () => {
    familyStore.failNext = { method: "DELETE", path: "/me", code: "internal", status: 500 };
    const auth = signedIn();
    const { router } = renderApp("/settings", auth);
    const { dialog, password } = await submitDelete();
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "Something went wrong. Please try again.",
    );
    expect(password).toHaveValue("right-pass");
    expect(auth.signOut).not.toHaveBeenCalled();
    expect(router.state.location.pathname).toBe("/settings");
    expect(screen.getByRole("heading", { level: 1, name: "Settings" })).toBeInTheDocument();
  });

  it("does not call a rate limit a wrong password", async () => {
    signInWithPassword.mockResolvedValueOnce({
      data: { session: null },
      error: { message: "Too many requests", code: "over_request_rate_limit", status: 429 },
    } as never);
    renderApp("/settings", signedIn());
    const { dialog } = await submitDelete();
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "Too many requests. Please wait a moment and try again.",
    );
    expect(within(dialog).queryByText(/That password isn't right/)).not.toBeInTheDocument();
    expect(lastRequest("DELETE", "/me")).toBeUndefined();
  });

  it("clears the password and error when the dialog is reopened", async () => {
    renderApp("/settings", signedIn());
    const { user, dialog } = await submitDelete("wrong-pass");
    expect(await within(dialog).findByText(/That password isn't right/)).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
    await user.click(screen.getByRole("button", { name: "Delete my account" }));
    const again = screen.getByRole("dialog", { name: "Delete your account?" });
    expect(within(again).getByLabelText("Your password")).toHaveValue("");
    expect(within(again).queryByText(/That password isn't right/)).not.toBeInTheDocument();
  });

  it("saves a language switch to the profile", async () => {
    const user = userEvent.setup();
    renderApp("/settings", signedIn());
    await screen.findByRole("switch", { name: /health conditions/ });
    const settingsGroup = screen.getAllByRole("group", { name: "Language" }).at(-1);
    if (!settingsGroup) throw new Error("no language selector");
    await user.click(within(settingsGroup).getByRole("button", { name: "हिन्दी" }));
    await waitFor(() =>
      expect(lastRequest("PUT", "/me/settings")?.body).toEqual({
        language: "hi",
        remove_purifier: false,
      }),
    );
  });
});

describe("Dashboard (signed in)", () => {
  it("opens at the saved home area", async () => {
    familyStore.home = { label: "Pune", grid_cell: "185_738", lat: 18.55, lon: 73.85 };
    let url = "";
    server.use(
      http.get(`${API_BASE_URL}/aqi/current`, ({ request }) => {
        url = request.url;
        return HttpResponse.json({});
      }),
    );
    renderApp("/", signedIn());
    await waitFor(() => expect(url).toContain("lat=18.55"));
    expect(url).toContain("lon=73.85");
    expect(screen.queryByRole("link", { name: /Set up your family/ })).toBeNull();
  });

  it("invites a new account to set up the family", async () => {
    newAccount();
    renderApp("/", signedIn());
    expect(await screen.findByRole("link", { name: "Set up your family" })).toHaveAttribute(
      "href",
      "/onboarding",
    );
  });
});

describe("Home area labels", () => {
  it("saves a GPS home without a label and shows it as 'Near you'", async () => {
    familyStore.home = { label: null, grid_cell: "286_772", lat: 28.65, lon: 77.25 };
    renderApp("/settings", signedIn());
    expect(await screen.findByText("Current: Near you")).toBeInTheDocument();
  });

  it("shows the town for a GPS home when it is known", async () => {
    server.use(
      http.get(`${API_BASE_URL}/geo/reverse`, () =>
        HttpResponse.json({
          place: { name: "Delhi", region: null },
          grid_cell: "286_772",
          source: "OpenStreetMap",
          attribution: "© OpenStreetMap contributors",
        }),
      ),
    );
    familyStore.home = { label: null, grid_cell: "286_772", lat: 28.65, lon: 77.25 };
    renderApp("/settings", signedIn());
    expect(await screen.findByText("Current: Near Delhi")).toBeInTheDocument();
  });
});

describe("Their usual day and the two health questions", () => {
  it("adds parts of the day and the yes/no answers to a member", async () => {
    const user = userEvent.setup();
    renderApp("/family", signedIn());
    await user.click(await screen.findByRole("button", { name: "Add member" }));
    const dialog = screen.getByRole("dialog", { name: "Add a family member" });
    await user.type(within(dialog).getByLabelText("Nickname"), "Nani");
    await user.click(within(dialog).getByRole("radio", { name: "60+ years" }));

    const day = within(dialog).getByRole("group", { name: "Their usual day (optional)" });
    await user.click(within(day).getByRole("button", { name: "Add a part of the day" }));
    await user.click(within(day).getByRole("button", { name: "Add a part of the day" }));
    const parts = within(day).getAllByRole("listitem");
    expect(parts).toHaveLength(2);
    // Change the second part (school by default) to an evening walk, 1 hour.
    await user.selectOptions(within(nth(parts, 1)).getByLabelText("What"), "walk");
    await user.selectOptions(within(nth(parts, 1)).getByLabelText("Usually starts"), "18");
    await user.selectOptions(within(nth(parts, 1)).getByLabelText("How long"), "60");
    await user.selectOptions(
      within(nth(parts, 1)).getByLabelText("How hard they breathe"),
      "light",
    );
    // Remove the first one.
    await user.click(within(nth(parts, 0)).getByRole("button", { name: /^Remove Walk at/ }));
    expect(within(day).getAllByRole("listitem")).toHaveLength(1);

    await user.click(
      within(dialog).getByRole("checkbox", { name: "Sleeps in the room with the air purifier" }),
    );
    const inhaler = within(dialog).getByRole("checkbox", { name: "Carries a reliever inhaler" });
    await user.click(inhaler);
    // With no condition chosen, a gentle hint suggests adding one.
    expect(within(dialog).getByText(/you can add it above as well/)).toBeInTheDocument();
    await user.click(
      within(dialog).getByRole("checkbox", { name: "Gets breathless easily on bad air days" }),
    );
    expect(await axeViolations(dialog)).toEqual([]);
    await user.click(within(dialog).getByRole("button", { name: "Save" }));

    await screen.findByRole("article", { name: "Nani" });
    expect(lastRequest("POST", "/members")?.body).toMatchObject({
      nickname: "Nani",
      routine: [{ kind: "walk", start_hour: 18, minutes: 60, effort: "light" }],
      sleeps_in_purifier_room: true,
      reliever_inhaler: true,
      breathless_easily: true,
    });
  });

  it("never sends the health answers without health consent", async () => {
    familyStore.consent = { health: false, current: true };
    const user = userEvent.setup();
    renderApp("/family", signedIn());
    await user.click(await screen.findByRole("button", { name: "Add member" }));
    const dialog = screen.getByRole("dialog", { name: "Add a family member" });
    expect(
      within(dialog).queryByRole("checkbox", { name: "Carries a reliever inhaler" }),
    ).toBeNull();
    await user.type(within(dialog).getByLabelText("Nickname"), "Ravi");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    await screen.findByRole("article", { name: "Ravi" });
    const body = lastRequest("POST", "/members")?.body as Record<string, unknown>;
    expect(body).not.toHaveProperty("reliever_inhaler");
    expect(body).not.toHaveProperty("breathless_easily");
    expect(body).not.toHaveProperty("conditions");
  });
});

describe("Settings: purifier and AI explanations", () => {
  it("saves, checks and removes the purifier", async () => {
    const user = userEvent.setup();
    const { container } = renderApp("/settings", signedIn());
    const section = await screen.findByRole("region", { name: "Air purifier" });
    await user.type(within(section).getByLabelText("CADR (m³/h)"), "5");
    await user.type(within(section).getByLabelText("Room size (m²)"), "१२"); // Hindi digits
    await user.click(within(section).getByRole("button", { name: "Save purifier" }));
    expect(within(section).getByText("Enter a CADR from 10 to 3000.")).toBeInTheDocument();
    expect(within(section).getByLabelText("CADR (m³/h)")).toHaveFocus();

    await user.clear(within(section).getByLabelText("CADR (m³/h)"));
    await user.type(within(section).getByLabelText("CADR (m³/h)"), "250");
    await user.click(within(section).getByRole("button", { name: "Save purifier" }));
    expect(await within(section).findByText("Purifier saved.")).toBeInTheDocument();
    expect(lastRequest("PUT", "/me/settings")?.body).toEqual({
      language: null,
      remove_purifier: false,
      purifier: { cadr_m3h: 250, room_m2: 12 },
    });
    expect(within(section).getByText("Current: CADR 250 m³/h, room 12 m²")).toBeInTheDocument();
    expect(await axeViolations(container)).toEqual([]);

    await user.click(within(section).getByRole("button", { name: "Remove purifier" }));
    expect(await within(section).findByText("Purifier removed.")).toBeInTheDocument();
    expect(lastRequest("PUT", "/me/settings")?.body).toEqual({
      language: null,
      remove_purifier: true,
    });
  });

  it("turns AI explanations off and on", async () => {
    const user = userEvent.setup();
    renderApp("/settings", signedIn());
    const toggle = await screen.findByRole("switch", { name: /plain words \(AI\)/ });
    expect(toggle).toHaveAttribute("aria-checked", "true");
    await user.click(toggle);
    expect(await screen.findByText("AI explanations turned off and deleted.")).toBeInTheDocument();
    expect(toggle).toHaveAttribute("aria-checked", "false");
    expect(lastRequest("PUT", "/me/settings")?.body).toEqual({
      language: null,
      remove_purifier: false,
      ai_explanations: false,
    });
  });
});

describe("Review fixes: editor focus, deep link, switch label", () => {
  it("moves focus to the new part, and to the next one after a removal", async () => {
    const user = userEvent.setup();
    renderApp("/family", signedIn());
    await user.click(await screen.findByRole("button", { name: "Add member" }));
    const dialog = screen.getByRole("dialog", { name: "Add a family member" });
    const day = within(dialog).getByRole("group", { name: "Their usual day (optional)" });
    const add = () =>
      user.click(within(day).getByRole("button", { name: "Add a part of the day" }));
    await add();
    await waitFor(() =>
      expect(within(day).getByRole("group", { name: "Part 1: Walk" })).toContainElement(
        document.activeElement as HTMLElement,
      ),
    );
    for (let i = 0; i < 5; i++) await add();
    expect(within(day).queryByRole("button", { name: "Add a part of the day" })).toBeNull();
    expect(within(day).getByText("Up to 6 parts of the day.")).toBeInTheDocument();
    // Remove part 2 (School): focus goes to what is now part 2.
    await user.click(within(day).getByRole("button", { name: /^Remove School at/ }));
    await waitFor(() =>
      expect(within(day).getByRole("group", { name: /^Part 2:/ })).toContainElement(
        document.activeElement as HTMLElement,
      ),
    );
    expect(within(day).getByRole("button", { name: "Add a part of the day" })).toBeInTheDocument();
  });

  it("opens a member's form from a plan page link", async () => {
    renderApp("/family?edit=aaaaaaaa-0000-4000-8000-000000000001", signedIn());
    expect(await screen.findByRole("dialog", { name: "Edit Dad" })).toBeInTheDocument();
  });

  it("flips the AI switch from its words too", async () => {
    const user = userEvent.setup();
    renderApp("/settings", signedIn());
    const toggle = await screen.findByRole("switch", { name: /plain words \(AI\)/ });
    await user.click(screen.getByText("Explain each person's plan in plain words (AI)"));
    await waitFor(() => expect(toggle).toHaveAttribute("aria-checked", "false"));
  });
});
