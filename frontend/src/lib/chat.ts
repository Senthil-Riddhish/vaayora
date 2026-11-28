import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { currentLanguage, type Language } from "../i18n";
import {
  ApiError,
  chatHistory,
  clearChatHistory,
  sendChat,
  type ChatHistoryMessage,
  type ChatOut,
  type ChatTurn,
} from "./api";
import { useAuth } from "./auth";
import { readGuestChat, removeGuestChat, writeGuestChat } from "./chatStorage";
import { localDateIso } from "./format";
import { readStoredLocation } from "./location";

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  /** Language the text is in (screen readers switch voice per message). */
  language: Language;
  /** The full answer (facts, chart, sources) for assistant messages. */
  answer?: ChatOut | undefined;
  /** An error code when the question could not be answered. */
  error?: string;
  /** For errors: the question to send again with "Try again". */
  question?: string;
  /** Loaded from today's saved chat, not new in this visit (not announced or scrolled to). */
  restored?: boolean;
}

const HISTORY_TURNS = 4;

function fromServer(message: ChatHistoryMessage): ChatMessage {
  return {
    id: message.id,
    role: message.role,
    text: message.text,
    language: message.language,
    answer: message.answer ?? undefined,
    restored: true,
  };
}

let counter = 0;
function newId() {
  counter += 1;
  return `local-${Date.now()}-${counter}`;
}

interface Owner {
  signedIn: boolean;
  userId: string;
  today: string;
}

/**
 * Today's chat.
 * - Signed in: saved to the account by the backend (encrypted, deleted the next day) and
 *   loaded from there, so it's still here after leaving the page or on another device.
 * - Guests: kept in this tab only (see chatStorage.ts). Never stored on the server.
 */
export function useChat() {
  const { session, status } = useAuth();
  const queryClient = useQueryClient();
  const signedIn = status === "signedIn";
  const token = signedIn ? (session?.access_token ?? null) : null;
  const today = localDateIso();
  const userId = signedIn ? (session?.user.id ?? "anon") : "guest";

  const history = useQuery({
    queryKey: ["chat-history", userId, today],
    queryFn: async ({ signal }) =>
      (await chatHistory(token ?? "", today, signal)).messages.map(fromServer),
    enabled: signedIn && token !== null,
    staleTime: 60_000,
  });
  const [guest, setGuest] = useState<{ date: string; messages: ChatMessage[] }>(() => ({
    date: today,
    messages: readGuestChat(today).map((m) => ({ ...m, restored: true })),
  }));

  const messages = useMemo<ChatMessage[]>(
    () => (signedIn ? (history.data ?? []) : guest.date === today ? guest.messages : []),
    [signedIn, history.data, guest, today],
  );

  // Who the chat currently belongs to. An answer that arrives after the user signed in or out
  // is dropped rather than stored under the wrong owner.
  const current = useRef<Owner>({ signedIn, userId, today });
  useEffect(() => {
    current.current = { signedIn, userId, today };
  }, [signedIn, userId, today]);

  // Writes go to the query cache (signed in) or straight to tab storage (guests), so an answer
  // that arrives after the user left the page still lands in today's chat.
  const update = useCallback(
    (owner: Owner, change: (messages: ChatMessage[]) => ChatMessage[]) => {
      const now = current.current;
      if (owner.userId !== now.userId || owner.today !== now.today) return;
      if (owner.signedIn) {
        queryClient.setQueryData<ChatMessage[]>(["chat-history", owner.userId, owner.today], (m) =>
          change(m ?? []),
        );
        return;
      }
      const next = change(readGuestChat(owner.today));
      writeGuestChat(owner.today, next);
      setGuest({ date: owner.today, messages: next });
    },
    [queryClient],
  );

  const mutation = useMutation({
    mutationFn: (variables: {
      text: string;
      history: ChatTurn[];
      language: Language;
      owner: Owner;
    }) =>
      sendChat(token, {
        message: variables.text,
        history: variables.history,
        language: variables.language,
        // Guests: the place chosen on the Dashboard. Signed in: the backend uses the home area.
        place: variables.owner.signedIn ? null : readStoredLocation(),
        localDate: variables.owner.signedIn ? variables.owner.today : null,
      }),
    // Hook-level callbacks still run if the page was left while the answer was on its way.
    onSuccess: (answer, variables) =>
      update(variables.owner, (m) => [
        ...m,
        { id: newId(), role: "assistant", text: answer.reply, language: answer.language, answer },
      ]),
    onError: (error, variables) =>
      update(variables.owner, (m) => [
        ...m,
        {
          id: newId(),
          role: "assistant",
          text: "",
          language: variables.language,
          question: variables.text,
          error: error instanceof ApiError ? error.code : "generic",
        },
      ]),
  });

  const ask = useCallback(
    (question: string, earlier: ChatMessage[]) => {
      const turns: ChatTurn[] = earlier
        .filter((m) => !m.error)
        .slice(-HISTORY_TURNS)
        .map((m) => ({ role: m.role, text: m.text.slice(0, 1000) }));
      mutation.mutate({
        text: question,
        history: turns,
        language: currentLanguage(),
        owner: { ...current.current },
      });
    },
    [mutation],
  );

  // Wait until sign-in is confirmed and today's chat has loaded before anything is sent.
  const loading = status === "loading" || (signedIn && history.isPending);

  /** Returns false (and changes nothing) when the text is empty, loading or pending. */
  const send = useCallback(
    (text: string): boolean => {
      const clean = text.trim();
      if (!clean || mutation.isPending || loading) return false;
      update({ ...current.current }, (m) => [
        ...m,
        { id: newId(), role: "user", text: clean, language: currentLanguage() },
      ]);
      ask(clean, messages);
      return true;
    },
    [ask, loading, messages, mutation.isPending, update],
  );

  /** Ask a failed question again; the error turn is replaced by the new answer. */
  const retry = useCallback(
    (failed: ChatMessage) => {
      if (!failed.question || mutation.isPending) return;
      const earlier = messages.filter((m) => m.id !== failed.id);
      update({ ...current.current }, () => earlier);
      ask(failed.question, earlier.slice(0, -1));
    },
    [ask, messages, mutation.isPending, update],
  );

  const clearRemote = useMutation({
    mutationFn: () => clearChatHistory(token ?? "", today),
    // If the server kept it, show what's still saved rather than a misleading empty chat.
    onError: () => void history.refetch(),
  });

  const clear = useCallback(() => {
    update({ ...current.current }, () => []);
    mutation.reset();
    if (signedIn) clearRemote.mutate();
    else removeGuestChat();
  }, [clearRemote, mutation, signedIn, update]);

  return {
    messages,
    send,
    retry,
    clear,
    pending: mutation.isPending,
    loading,
    historyError: signedIn && history.isError,
    reloadHistory: () => void history.refetch(),
  };
}
