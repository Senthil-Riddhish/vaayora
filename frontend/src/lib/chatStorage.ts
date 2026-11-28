import type { ChatMessage } from "./chat";

/**
 * A guest's chat, kept in this tab only (sessionStorage): cleared when the tab closes or on
 * sign-in / sign-out, and ignored once the date changes. Never stored on the server.
 * Separate from chat.ts so the sign-out code doesn't pull the chat page into the first load.
 */
const GUEST_KEY = "vaayora.chat.guest";

export function removeGuestChat() {
  try {
    window.sessionStorage.removeItem(GUEST_KEY);
  } catch {
    // storage blocked: nothing kept anyway
  }
}

export function readGuestChat(today: string): ChatMessage[] {
  try {
    const raw = window.sessionStorage.getItem(GUEST_KEY);
    const parsed = raw ? (JSON.parse(raw) as { date?: string; messages?: ChatMessage[] }) : null;
    return parsed?.date === today && Array.isArray(parsed.messages) ? parsed.messages : [];
  } catch {
    return [];
  }
}

export function writeGuestChat(today: string, messages: ChatMessage[]) {
  try {
    window.sessionStorage.setItem(GUEST_KEY, JSON.stringify({ date: today, messages }));
  } catch {
    // storage blocked (private mode): the chat lasts while the page is open
  }
}
