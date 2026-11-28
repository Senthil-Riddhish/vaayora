import "@testing-library/jest-dom/vitest";
import "../i18n";

import { cleanup } from "@testing-library/react";
import { afterAll, afterEach, beforeAll, beforeEach } from "vitest";

import i18n from "../i18n";
import { resetChatStore, resetFamilyStore, resetPlanStore, server } from "./server";

// Any request without a handler fails the test (no real network in unit tests).
beforeAll(() => server.listen({ onUnhandledFrame: "error" }));
// Hindi text loads on demand in the app; load it once up front so tests never race it.
beforeAll(async () => {
  await i18n.loadLanguages("hi");
});
afterAll(() => server.close());

// Recharts' ResponsiveContainer needs ResizeObserver, which jsdom lacks.
class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= ResizeObserverStub as unknown as typeof ResizeObserver;

// jsdom has <dialog> but not showModal/close; enough of them for tests.
if (!HTMLDialogElement.prototype.showModal) {
  HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
    this.open = false;
  };
}

beforeEach(async () => {
  window.localStorage.clear();
  window.sessionStorage.clear();
  await i18n.changeLanguage("en");
});

afterEach(() => {
  cleanup();
  server.resetHandlers();
  resetFamilyStore();
  resetPlanStore();
  resetChatStore();
});
