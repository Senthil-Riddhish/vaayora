import { http, HttpResponse } from "msw";

import { API_BASE_URL, type ChatHistoryMessage, type ChatOut } from "../lib/api";

/** Stand-in for POST /chat: records what the browser sends; answers can be swapped per test. */
export const chatStore: {
  requests: { body: Record<string, unknown>; authorization: string | null }[];
  answer: (body: Record<string, unknown>) => ChatOut | Response;
  /** Today's saved chat for the signed-in test user (like the backend's chat_messages). */
  saved: ChatHistoryMessage[];
  historyRequests: { method: string; date: string | null }[];
} = { requests: [], answer: defaultAnswer, saved: [], historyRequests: [] };

export function makeAnswer(overrides: Partial<ChatOut> = {}): ChatOut {
  return {
    reply: "Air now: Very poor, AQI 351. Main pollutant: PM2.5.",
    intent: "aqi_now",
    mode: "fast",
    language: "en",
    facts: { air_now: { aqi: 351 } },
    chart: null,
    sources: [
      {
        source: "open_meteo",
        observed_at: "2026-11-28T03:00:00Z",
        is_stale: false,
        station_name: null,
      },
    ],
    disclaimer: null,
    sign_in_required: false,
    saved: false,
    ...overrides,
  };
}

function defaultAnswer(body: Record<string, unknown>): ChatOut {
  return makeAnswer({ reply: `Answer to: ${String(body.message)}` });
}

export function resetChatStore() {
  chatStore.requests = [];
  chatStore.answer = defaultAnswer;
  chatStore.saved = [];
  chatStore.historyRequests = [];
}

let savedId = 1;
function savedMessage(
  role: "user" | "assistant",
  text: string,
  answer: ChatOut | null = null,
): ChatHistoryMessage {
  return {
    id: `00000000-0000-4000-8000-${String(savedId++).padStart(12, "0")}`,
    role,
    language: "en",
    text,
    answer,
    created_at: "2026-11-28T05:00:00Z",
  };
}

export const chatHandlers = [
  http.post(`${API_BASE_URL}/chat`, async ({ request }) => {
    const body = (await request.json()) as Record<string, unknown>;
    chatStore.requests.push({ body, authorization: request.headers.get("authorization") });
    const answer = chatStore.answer(body);
    if (answer instanceof Response) return answer;
    // Signed in with a date: saved, like the backend does.
    const signedIn = request.headers.get("authorization") === "Bearer test-access-token";
    if (signedIn && body.local_date) {
      chatStore.saved.push(savedMessage("user", String(body.message)));
      chatStore.saved.push(savedMessage("assistant", answer.reply, answer));
      return HttpResponse.json({ ...answer, saved: true });
    }
    return HttpResponse.json(answer);
  }),
  http.get(`${API_BASE_URL}/chat/history`, ({ request }) => {
    const url = new URL(request.url);
    chatStore.historyRequests.push({ method: "GET", date: url.searchParams.get("local_date") });
    if (request.headers.get("authorization") !== "Bearer test-access-token") {
      return HttpResponse.json({ error: { code: "unauthorized", message: "x" } }, { status: 401 });
    }
    return HttpResponse.json({
      local_date: url.searchParams.get("local_date"),
      messages: chatStore.saved,
    });
  }),
  http.delete(`${API_BASE_URL}/chat/history`, ({ request }) => {
    const url = new URL(request.url);
    chatStore.historyRequests.push({ method: "DELETE", date: url.searchParams.get("local_date") });
    chatStore.saved = [];
    return new HttpResponse(null, { status: 204 });
  }),
];
