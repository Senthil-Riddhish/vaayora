import { CircleAlert, Send } from "lucide-react";
import { useEffect, useId, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { useTranslation } from "react-i18next";

import { ChatMessageView } from "../components/chat/ChatMessageView";
import { Button, ButtonLink } from "../components/ui/Button";
import { PageContainer } from "../components/ui/PageContainer";
import { useAuth } from "../lib/auth";
import { useChat } from "../lib/chat";
import { formatNumber } from "../lib/format";
import { useDocumentTitle } from "../lib/useDocumentTitle";

const MAX_CHARS = 500;
const SUGGESTIONS = ["suggestion1", "suggestion2", "suggestion3", "suggestion4"] as const;

/** Chat for everyone: guests ask about the air; signed-in users also about their family. */
export default function Chat() {
  const { t } = useTranslation();
  useDocumentTitle(t("chat.pageTitle"));
  const { status } = useAuth();
  const { messages, send, retry, clear, pending, loading, historyError, reloadHistory } = useChat();
  const [text, setText] = useState("");
  const [empty, setEmpty] = useState(false);
  const [cleared, setCleared] = useState(false);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const lastAssistantRef = useRef<HTMLLIElement>(null);
  const ids = { input: useId(), limit: useId(), error: useId(), suggestions: useId() };
  const timeZone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  const last = messages.at(-1);

  // Announce only the reply text (not charts, tables or sources) in a dedicated live region.
  const stale = last?.answer?.sources.some((s) => s.is_stale);
  // A restored chat (today's saved messages) is not new: nothing is announced on arrival.
  const fresh = last?.role === "assistant" && !last.restored;
  const announcement = cleared
    ? t("chat.cleared")
    : !fresh || !last
      ? ""
      : last.error
        ? `${t("chat.errorPrefix")} ${t(last.error === "rate_limited" ? "chat.rateLimited" : (`errors.${last.error}` as "errors.generic"))}`
        : `${t("chat.assistant")}: ${last.text}${stale ? ` ${t("aqi.stale")}` : ""}`;

  // Bring the start of the newest answer into view (no smooth scroll with reduced motion).
  const freshId = fresh ? last.id : null;
  useEffect(() => {
    if (!freshId) return; // never jump to a restored answer on page load
    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    lastAssistantRef.current?.scrollIntoView?.({
      behavior: reduce ? "auto" : "smooth",
      block: "start",
    });
  }, [freshId]);

  const submit = (event?: FormEvent) => {
    event?.preventDefault();
    if (pending || loading) return; // keep the text; it can be sent once ready
    if (!text.trim()) {
      setEmpty(true);
      inputRef.current?.focus();
      return;
    }
    if (send(text)) {
      setText("");
      setEmpty(false);
      setCleared(false);
    }
    inputRef.current?.focus();
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    // Enter sends; Shift+Enter adds a line. Not while an input method (e.g. Hindi) is
    // composing: Safari reports the committing Enter as keyCode 229.
    const composing = event.nativeEvent.isComposing || event.keyCode === 229;
    if (event.key === "Enter" && !event.shiftKey && !composing) {
      event.preventDefault();
      submit();
    }
  };

  const onClear = () => {
    clear();
    setCleared(true);
    inputRef.current?.focus();
  };

  return (
    <PageContainer title={t("chat.title")} subtitle={t("chat.intro")} width="reading">
      {status === "signedOut" ? (
        <div className="mb-6 flex flex-col gap-3 rounded-md bg-surface-soft p-4 tablet:flex-row tablet:items-center tablet:justify-between">
          <p className="text-body-sm text-body">{t("chat.guestNote")}</p>
          <ButtonLink to="/login" variant="secondary" size="sm" className="shrink-0">
            {t("chat.signInCta")}
          </ButtonLink>
        </div>
      ) : null}
      {/* Space kept while sign-in is checked, so nothing shifts when the note appears. */}
      <p className="mb-6 min-h-5 text-caption-sm text-muted">
        {status === "loading"
          ? null
          : t(status === "signedIn" ? "chat.savedNote" : "chat.guestKept")}
      </p>
      <p role="status" className="sr-only">
        {loading ? t("chat.loadingHistory") : ""}
      </p>

      <section aria-label={t("chat.conversation")}>
        {historyError ? (
          <div
            role="alert"
            className="mb-4 flex flex-col items-start gap-2 rounded-md border border-hairline p-4"
          >
            <p className="flex items-start gap-2 text-body-sm text-body">
              <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-error" />
              {t("chat.historyError")}
            </p>
            <Button variant="tertiary" size="sm" className="-ml-2" onClick={reloadHistory}>
              {t("errors.retry")}
            </Button>
          </div>
        ) : null}
        {loading ? (
          <div aria-hidden="true" className="flex flex-col gap-4">
            <div
              aria-hidden="true"
              className="ml-auto h-12 w-2/3 rounded-md bg-surface-soft motion-safe:animate-pulse"
            />
            <div
              aria-hidden="true"
              className="h-24 w-5/6 rounded-md bg-surface-soft motion-safe:animate-pulse"
            />
          </div>
        ) : null}
        <ol className="flex flex-col gap-4">
          {messages.map((message) => (
            <ChatMessageView
              key={message.id}
              ref={message === last && message.role === "assistant" ? lastAssistantRef : undefined}
              message={message}
              timeZone={timeZone}
              onRetry={pending ? undefined : () => retry(message)}
            />
          ))}
        </ol>
        {pending ? (
          <p role="status" className="mt-4 flex items-center gap-2 text-body-sm text-muted">
            <span aria-hidden="true" className="flex gap-1">
              {[0, 1, 2].map((dot) => (
                <span
                  key={dot}
                  className="size-1.5 rounded-full bg-muted motion-safe:animate-pulse"
                  style={{ animationDelay: `${dot * 150}ms` }}
                />
              ))}
            </span>
            {t("chat.thinking")}
          </p>
        ) : null}
      </section>
      {/* Outside the conversation list so the reply text exists once in it. */}
      <p
        className="sr-only"
        aria-live="polite"
        lang={fresh && !last.error ? last.language : undefined}
      >
        {announcement}
      </p>

      {messages.length === 0 && !loading && !historyError ? (
        <section aria-labelledby={ids.suggestions} className="mt-2">
          <h2 id={ids.suggestions} className="text-title-md text-ink">
            {t("chat.suggestionsTitle")}
          </h2>
          <ul className="mt-3 flex flex-wrap gap-2">
            {SUGGESTIONS.map((key) => (
              <li key={key}>
                <button
                  type="button"
                  onClick={() => {
                    if (send(t(`chat.${key}`))) setCleared(false);
                    inputRef.current?.focus();
                  }}
                  className="min-h-11 rounded-full border border-hairline px-4 py-2 text-left text-body-sm text-ink transition-colors duration-150 hover:border-ink active:bg-surface-strong motion-reduce:transition-none"
                >
                  {t(`chat.${key}`)}
                </button>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <form onSubmit={submit} className="mt-6 flex flex-col gap-2" noValidate>
        <label htmlFor={ids.input} className="text-caption text-ink">
          {t("chat.inputLabel")}
        </label>
        <textarea
          ref={inputRef}
          id={ids.input}
          value={text}
          rows={2}
          maxLength={MAX_CHARS}
          placeholder={t("chat.placeholder")}
          onChange={(event) => {
            setText(event.target.value);
            if (empty) setEmpty(false);
          }}
          onKeyDown={onKeyDown}
          aria-describedby={empty ? `${ids.limit} ${ids.error}` : ids.limit}
          aria-invalid={empty || undefined}
          className={[
            "min-h-14 w-full resize-y rounded-sm border bg-canvas px-3 py-3 text-body-md text-ink",
            "placeholder:text-muted focus:outline-2 focus:-outline-offset-2",
            empty ? "border-error focus:outline-error" : "border-muted-soft focus:outline-ink",
          ].join(" ")}
        />
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-caption-sm text-muted">
            <span id={ids.limit} className="sr-only">
              {t("chat.limit", { max: formatNumber(MAX_CHARS) })}
            </span>
            <span aria-hidden="true">
              {t("chat.counter", {
                count: formatNumber(text.length),
                max: formatNumber(MAX_CHARS),
              })}
            </span>
          </p>
          <div className="flex gap-2">
            {messages.length > 0 ? (
              <Button variant="tertiary" size="sm" onClick={onClear} disabled={pending}>
                {t("chat.clear")}
              </Button>
            ) : null}
            <Button
              type="submit"
              size="sm"
              aria-disabled={pending || loading || undefined}
              icon={<Send aria-hidden="true" className="size-4" strokeWidth={1.75} />}
            >
              {t("chat.send")}
            </Button>
          </div>
        </div>
        {empty ? (
          <p
            id={ids.error}
            role="alert"
            className="flex items-start gap-1.5 text-body-sm text-error"
          >
            <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
            <span>{t("chat.empty")}</span>
          </p>
        ) : null}
      </form>
    </PageContainer>
  );
}
