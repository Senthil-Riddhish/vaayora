import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import i18n from "../../i18n";
import { API_BASE_URL } from "../../lib/api";
import { chatStore, makeAnswer } from "../../test/chatFixtures";
import { server } from "../../test/server";
import { authState, axeViolations, renderApp } from "../../test/utils";
import { localDateIso } from "../../lib/format";

const signedIn = () => authState("signedIn");
const log = () => screen.getByRole("region", { name: "Conversation" });

describe("Chat page", () => {
  it("lets a guest ask a suggested question, with sources and no axe violations", async () => {
    const user = userEvent.setup();
    const { container } = renderApp("/chat");
    expect(
      await screen.findByRole("heading", { level: 1, name: "Ask Vaayora" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/You're not signed in/)).toBeInTheDocument();
    expect(await axeViolations(container)).toEqual([]);

    await user.click(screen.getByRole("button", { name: "How is the air right now?" }));
    expect(
      await within(log()).findByText("Answer to: How is the air right now?"),
    ).toBeInTheDocument();
    expect(within(log()).getByText("How is the air right now?")).toBeInTheDocument();
    expect(within(log()).getByText(/^Source: Open-Meteo, updated/)).toBeInTheDocument();
    // Guests send the Dashboard place, rounded to the ~11 km grid-cell centre; no token.
    const sent = chatStore.requests[0];
    expect(sent?.authorization).toBeNull();
    expect(sent?.body).toMatchObject({ language: "en", lat: 28.65, lon: 77.25, history: [] });
    expect(screen.getByRole("textbox", { name: "Your question" })).toHaveFocus();
    expect(await axeViolations(container)).toEqual([]);
  });

  it("sends with Enter, keeps Shift+Enter for new lines and checks for an empty question", async () => {
    const user = userEvent.setup();
    renderApp("/chat");
    const input = await screen.findByRole("textbox", { name: "Your question" });
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect(screen.getByText("Please type a question.")).toBeInTheDocument();
    expect(input).toHaveFocus();
    expect(input).toHaveAttribute("aria-invalid", "true");

    await user.type(input, "Is it safe{Shift>}{Enter}{/Shift}to walk?");
    expect(chatStore.requests).toHaveLength(0);
    expect(input).toHaveValue("Is it safe\nto walk?");
    expect(screen.getByText("19 of 500 characters")).toBeInTheDocument();
    expect(input).toHaveAccessibleDescription("Up to 500 characters.");
    await user.keyboard("{Enter}");
    expect(await within(log()).findByText(/Answer to: Is it safe/)).toBeInTheDocument();
    expect(input).toHaveValue("");
  });

  it("sends the last turns as history and signed-in users send their token, not a place", async () => {
    const user = userEvent.setup();
    renderApp("/chat", signedIn());
    const input = await screen.findByRole("textbox", { name: "Your question" });
    expect(screen.queryByText(/You're not signed in/)).toBeNull();
    for (const question of ["one", "two", "three", "four"]) {
      await user.type(input, `${question}{Enter}`);
      await within(log()).findByText(`Answer to: ${question}`);
    }
    const last = chatStore.requests.at(-1);
    expect(last?.authorization).toBe("Bearer test-access-token");
    expect(last?.body).not.toHaveProperty("lat");
    // Only the last 4 turns travel with the question.
    expect(last?.body.history).toEqual([
      { role: "user", text: "two" },
      { role: "assistant", text: "Answer to: two" },
      { role: "user", text: "three" },
      { role: "assistant", text: "Answer to: three" },
    ]);

    await user.click(screen.getByRole("button", { name: "Clear chat" }));
    expect(within(log()).queryAllByRole("listitem")).toHaveLength(0);
    expect(input).toHaveFocus(); // focus doesn't fall to the page
    expect(screen.getByText("Chat cleared.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Try asking" })).toBeInTheDocument();
  });

  it("shows a chart with a table view, the disclaimer and the offline note", async () => {
    chatStore.answer = () =>
      makeAnswer({
        reply: "Dad should go out only at the cleanest time.",
        intent: "activity_timing",
        mode: "template",
        disclaimer: "General guidance, not medical advice.",
        chart: {
          kind: "risk",
          timezone: "Asia/Kolkata",
          title: "Dad's risk, hour by hour",
          points: [
            { time: "2026-11-28T09:30:00Z", aqi: 250, category: "poor", risk: "very_high" },
            { time: "2026-11-28T10:30:00Z", aqi: 180, category: "moderate", risk: "high" },
          ],
        },
      });
    const user = userEvent.setup();
    renderApp("/chat", signedIn());
    await user.type(
      await screen.findByRole("textbox", { name: "Your question" }),
      "Can Dad walk?{Enter}",
    );
    const answer = await within(log()).findByText("Dad should go out only at the cleanest time.");
    const item = answer.closest("li") as HTMLElement;
    expect(within(item).getByText(/General guidance, not medical advice/)).toBeInTheDocument();
    expect(within(item).getByText(/built straight from our data/)).toBeInTheDocument();
    await user.click(within(item).getByRole("button", { name: "Table" }));
    const table = within(item).getByRole("table", { name: "Dad's risk, hour by hour" });
    expect(within(table).getAllByRole("row")).toHaveLength(3);
    expect(within(table).getByText("High risk")).toBeInTheDocument();
  });

  it("offers sign-in when a guest asks about their family", async () => {
    chatStore.answer = () =>
      makeAnswer({
        reply: "Sign in to get advice made for your family.",
        sign_in_required: true,
        sources: [],
      });
    const user = userEvent.setup();
    renderApp("/chat");
    await user.type(
      await screen.findByRole("textbox", { name: "Your question" }),
      "my dad?{Enter}",
    );
    const answer = await within(log()).findByText(/Sign in to get advice/);
    const item = answer.closest("li") as HTMLElement;
    expect(within(item).getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/login");
  });

  it("explains errors in plain words", async () => {
    chatStore.answer = () =>
      HttpResponse.json(
        { error: { code: "rate_limited", message: "x" } },
        { status: 429 },
      ) as Response;
    const user = userEvent.setup();
    renderApp("/chat");
    await user.type(await screen.findByRole("textbox", { name: "Your question" }), "hi{Enter}");
    expect(
      await within(log()).findByText(
        "You've reached the chat limit for this hour. Please try again later.",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
  });

  it("asks in Hindi when Hindi is chosen", async () => {
    await i18n.changeLanguage("hi");
    const user = userEvent.setup();
    renderApp("/chat");
    expect(
      await screen.findByRole("heading", { level: 1, name: "वायोरा से पूछें" }),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "अभी हवा कैसी है?" }));
    await within(screen.getByRole("region", { name: "बातचीत" })).findByText(/Answer to:/);
    expect(chatStore.requests[0]?.body.language).toBe("hi");
    await i18n.changeLanguage("en");
  });
});

describe("Chat page: review fixes", () => {
  it("keeps a question typed while an answer is loading", async () => {
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    server.use(
      http.post(`${API_BASE_URL}/chat`, async () => {
        await gate;
        return HttpResponse.json(makeAnswer({ reply: "Answer to: first" }));
      }),
    );
    const user = userEvent.setup();
    renderApp("/chat");
    const input = await screen.findByRole("textbox", { name: "Your question" });
    await user.type(input, "first{Enter}");
    expect(await screen.findByText("Working it out…")).toBeInTheDocument();
    await user.type(input, "second{Enter}");
    expect(input).toHaveValue("second"); // not cleared, not lost
    release();
    expect(await within(log()).findByText("Answer to: first")).toBeInTheDocument();
    expect(within(log()).queryByText("second")).toBeNull(); // only sent when the user does
  });

  it("announces only the reply and marks each message's language", async () => {
    const user = userEvent.setup();
    renderApp("/chat");
    await user.type(await screen.findByRole("textbox", { name: "Your question" }), "hi{Enter}");
    const answer = await within(log()).findByText("Answer to: hi");
    expect(answer.closest("li")).toHaveAttribute("lang", "en");
    expect(screen.getByText("Vaayora: Answer to: hi")).toHaveAttribute("aria-live", "polite");
  });

  it("announces an empty question as an error", async () => {
    const user = userEvent.setup();
    renderApp("/chat");
    await user.click(await screen.findByRole("button", { name: "Send" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Please type a question.");
  });

  it("offers Try again after a failure and replaces the error with the answer", async () => {
    let fail = true;
    chatStore.answer = (body) =>
      fail
        ? (HttpResponse.json(
            { error: { code: "air_data_unavailable", message: "x" } },
            { status: 503 },
          ) as Response)
        : makeAnswer({ reply: `Answer to: ${String(body.message)}` });
    const user = userEvent.setup();
    renderApp("/chat");
    await user.type(await screen.findByRole("textbox", { name: "Your question" }), "air?{Enter}");
    const retry = await within(log()).findByRole("button", { name: "Try again" });
    fail = false;
    await user.click(retry);
    expect(await within(log()).findByText("Answer to: air?")).toBeInTheDocument();
    expect(within(log()).queryByRole("button", { name: "Try again" })).toBeNull();
    expect(within(log()).getAllByText("air?")).toHaveLength(1); // the question isn't duplicated
    expect(chatStore.requests.at(-1)?.body.history).toEqual([]);
  });
});

describe("Today's chat history", () => {
  it("is still there after leaving the chat and coming back (signed in)", async () => {
    const user = userEvent.setup();
    const { router } = renderApp("/chat", signedIn());
    expect(await screen.findByText(/Today's chat is saved to your account/)).toBeInTheDocument();
    await user.type(await screen.findByRole("textbox", { name: "Your question" }), "hello{Enter}");
    await within(log()).findByText("Answer to: hello");
    expect(chatStore.requests[0]?.body.local_date).toBe(localDateIso());

    await router.navigate("/family");
    await screen.findByRole("heading", { level: 1, name: "Your family" });
    await router.navigate("/chat");
    const conversation = await screen.findByRole("region", { name: "Conversation" });
    expect(await within(conversation).findByText("Answer to: hello")).toBeInTheDocument();
    expect(within(conversation).getByText("hello")).toBeInTheDocument();
  });

  it("loads today's saved chat, e.g. from another device", async () => {
    chatStore.saved = [
      {
        id: "00000000-0000-4000-8000-000000000101",
        role: "user",
        language: "en",
        text: "Saved question",
        answer: null,
        created_at: "2026-11-28T04:00:00Z",
      },
      {
        id: "00000000-0000-4000-8000-000000000102",
        role: "assistant",
        language: "en",
        text: "Saved answer",
        answer: makeAnswer({ reply: "Saved answer" }),
        created_at: "2026-11-28T04:00:01Z",
      },
    ];
    renderApp("/chat", signedIn());
    expect(await within(log()).findByText("Saved answer")).toBeInTheDocument();
    expect(within(log()).getByText(/^Source: Open-Meteo/)).toBeInTheDocument();
    expect(chatStore.historyRequests[0]).toEqual({ method: "GET", date: localDateIso() });
    expect(screen.queryByRole("heading", { name: "Try asking" })).toBeNull();
  });

  it("Clear chat deletes today's saved messages", async () => {
    const user = userEvent.setup();
    renderApp("/chat", signedIn());
    await user.type(await screen.findByRole("textbox", { name: "Your question" }), "hi{Enter}");
    await within(log()).findByText("Answer to: hi");
    await user.click(screen.getByRole("button", { name: "Clear chat" }));
    expect(within(log()).queryAllByRole("listitem")).toHaveLength(0);
    await waitFor(() =>
      expect(chatStore.historyRequests.at(-1)).toEqual({ method: "DELETE", date: localDateIso() }),
    );
    expect(chatStore.saved).toEqual([]);
  });

  it("keeps a guest's chat in this tab only, and not from another day", async () => {
    const user = userEvent.setup();
    const { router } = renderApp("/chat");
    expect(await screen.findByText(/clears when you close the tab or sign in/)).toBeInTheDocument();
    await user.type(
      await screen.findByRole("textbox", { name: "Your question" }),
      "guest q{Enter}",
    );
    await within(log()).findByText("Answer to: guest q");
    expect(chatStore.requests[0]?.body).not.toHaveProperty("local_date"); // never saved
    await router.navigate("/");
    await router.navigate("/chat");
    const conversation = await screen.findByRole("region", { name: "Conversation" });
    expect(await within(conversation).findByText("Answer to: guest q")).toBeInTheDocument();
    expect(window.localStorage.getItem("vaayora.chat.guest")).toBeNull(); // tab storage only
  });

  it("starts empty when the stored guest chat is from another day", async () => {
    window.sessionStorage.setItem(
      "vaayora.chat.guest",
      JSON.stringify({
        date: "2020-01-01",
        messages: [{ id: "x", role: "user", text: "old question", language: "en" }],
      }),
    );
    renderApp("/chat");
    expect(await screen.findByRole("heading", { name: "Try asking" })).toBeInTheDocument();
    expect(screen.queryByText("old question")).toBeNull();
  });
});

describe("Chat history: accessibility details", () => {
  it("doesn't announce a restored answer, but does announce a new one", async () => {
    chatStore.saved = [
      {
        id: "00000000-0000-4000-8000-000000000201",
        role: "assistant",
        language: "en",
        text: "Old saved answer",
        answer: makeAnswer({ reply: "Old saved answer" }),
        created_at: "2026-11-28T04:00:00Z",
      },
    ];
    const user = userEvent.setup();
    renderApp("/chat", signedIn());
    await within(log()).findByText("Old saved answer");
    expect(screen.queryByText("Vaayora: Old saved answer")).toBeNull();
    await user.type(screen.getByRole("textbox", { name: "Your question" }), "new{Enter}");
    expect(await screen.findByText("Vaayora: Answer to: new")).toHaveAttribute("lang", "en");
  });

  it("explains when today's chat can't be loaded and offers Try again", async () => {
    let fail = true;
    server.use(
      http.get(`${API_BASE_URL}/chat/history`, () =>
        fail
          ? HttpResponse.json(
              { error: { code: "database_unavailable", message: "x" } },
              { status: 503 },
            )
          : HttpResponse.json({ local_date: localDateIso(), messages: [] }),
      ),
    );
    const user = userEvent.setup();
    renderApp("/chat", signedIn());
    const alert = await screen.findByRole("alert", {}, { timeout: 5000 });
    expect(alert).toHaveTextContent("Couldn't load today's chat.");
    fail = false;
    await user.click(within(alert).getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
  });
});
