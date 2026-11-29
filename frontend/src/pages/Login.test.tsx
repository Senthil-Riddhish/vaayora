import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { renderApp } from "../test/utils";

const auth = vi.hoisted(() => ({
  signInWithPassword: vi.fn(),
  signUp: vi.fn(),
  resetPasswordForEmail: vi.fn(),
}));

vi.mock("../lib/supabase", () => ({
  getSupabase: () => Promise.resolve({ auth }),
  supabaseConfigured: true,
}));

const session = { access_token: "t", user: { email: "asha@example.com" } };

async function fill(email: string, password: string) {
  const user = userEvent.setup();
  if (email) await user.type(await screen.findByLabelText("Email"), email);
  if (password) await user.type(screen.getByLabelText("Password"), password);
  return user;
}

describe("Login page", () => {
  beforeEach(() => {
    auth.signInWithPassword.mockReset();
    auth.signUp.mockReset();
    auth.resetPasswordForEmail.mockReset();
  });

  it("shows field errors and does not call the server when empty", async () => {
    const user = userEvent.setup();
    renderApp("/login");
    await user.click(await screen.findByRole("button", { name: "Continue" }));
    expect(screen.getByText("Enter your email address.")).toBeInTheDocument();
    expect(screen.getByText("Enter your password.")).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByLabelText("Email")).toHaveFocus();
    expect(auth.signInWithPassword).not.toHaveBeenCalled();
  });

  it("focuses the password field when only the password is invalid", async () => {
    renderApp("/login");
    const user = await fill("asha@example.com", "");
    await user.click(screen.getByRole("button", { name: "Continue" }));
    expect(screen.getByLabelText("Password")).toHaveFocus();
  });

  it("keeps focus on the submit button while working and ignores repeat clicks", async () => {
    let finish: (value: unknown) => void = () => undefined;
    auth.signInWithPassword.mockReturnValue(new Promise((resolve) => (finish = resolve)));
    renderApp("/login");
    const user = await fill("asha@example.com", "correct-horse");
    const submit = screen.getByRole("button", { name: "Continue" });
    await user.click(submit);
    const working = await screen.findByRole("button", { name: "Please wait…" });
    expect(working).not.toBeDisabled();
    expect(working).toHaveAttribute("aria-disabled", "true");
    expect(working).toHaveFocus();
    await user.click(working);
    expect(auth.signInWithPassword).toHaveBeenCalledOnce();
    finish({ data: { session: null }, error: { code: "invalid_credentials" } });
    expect(await screen.findByRole("alert")).toBeInTheDocument();
  });

  it("signs in and goes to the requested page", async () => {
    auth.signInWithPassword.mockResolvedValue({ data: { session }, error: null });
    const { visited } = renderApp("/login?returnTo=%2Ffamily");
    const user = await fill("asha@example.com", "correct-horse");
    await user.click(screen.getByRole("button", { name: "Continue" }));
    expect(auth.signInWithPassword).toHaveBeenCalledWith({
      email: "asha@example.com",
      password: "correct-horse",
    });
    expect(visited).toContain("/family");
  });

  it("ignores an unsafe returnTo", async () => {
    auth.signInWithPassword.mockResolvedValue({ data: { session }, error: null });
    const { visited } = renderApp("/login?returnTo=%2F%2Fevil.example");
    const user = await fill("asha@example.com", "correct-horse");
    await user.click(screen.getByRole("button", { name: "Continue" }));
    expect(visited).toContain("/");
    expect(visited.some((path) => path.includes("evil"))).toBe(false);
  });

  it("shows a friendly message for wrong credentials", async () => {
    auth.signInWithPassword.mockResolvedValue({
      data: { session: null },
      error: { code: "invalid_credentials", status: 400, message: "Invalid login credentials" },
    });
    renderApp("/login");
    const user = await fill("asha@example.com", "wrong-pass");
    await user.click(screen.getByRole("button", { name: "Continue" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The email or password is not correct.",
    );
    expect(screen.queryByText("Invalid login credentials")).not.toBeInTheDocument();
  });

  it("create account requires 8+ characters and then signs up", async () => {
    auth.signUp.mockResolvedValue({ data: { session }, error: null });
    renderApp("/login");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Create account" }));
    expect(screen.getByRole("button", { name: "Create account" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    await user.type(screen.getByLabelText("Email"), "asha@example.com");
    await user.type(screen.getByLabelText("Password"), "short");
    await user.click(screen.getByRole("button", { name: "Continue" }));
    expect(screen.getByText("Use at least 8 characters for your password.")).toBeInTheDocument();
    expect(auth.signUp).not.toHaveBeenCalled();

    await user.type(screen.getByLabelText("Password"), "-and-longer");
    await user.click(screen.getByRole("button", { name: "Continue" }));
    expect(auth.signUp).toHaveBeenCalledOnce();
  });

  it("tells the user to check email when sign-up needs confirmation", async () => {
    auth.signUp.mockResolvedValue({ data: { session: null, user: {} }, error: null });
    renderApp("/login");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Create account" }));
    await user.type(screen.getByLabelText("Email"), "asha@example.com");
    await user.type(screen.getByLabelText("Password"), "long-enough-pass");
    await user.click(screen.getByRole("button", { name: "Continue" }));
    expect(await screen.findByText(/Check your inbox for asha@example.com/)).toBeInTheDocument();
  });

  it("gives the same answer when the email already has an account (no account probing)", async () => {
    auth.signUp.mockResolvedValue({
      data: { session: null, user: null },
      error: { code: "user_already_exists", message: "User already registered", status: 422 },
    });
    renderApp("/login");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Create account" }));
    await user.type(screen.getByLabelText("Email"), "asha@example.com");
    await user.type(screen.getByLabelText("Password"), "long-enough-pass");
    await user.click(screen.getByRole("button", { name: "Continue" }));
    expect(await screen.findByText(/Check your inbox for asha@example.com/)).toBeInTheDocument();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("forgot password sends a reset link without revealing if the account exists", async () => {
    auth.resetPasswordForEmail.mockResolvedValue({ data: {}, error: null });
    renderApp("/login");
    const user = await fill("asha@example.com", "");
    await user.click(screen.getByRole("button", { name: "Forgot password?" }));
    expect(auth.resetPasswordForEmail).toHaveBeenCalledWith("asha@example.com", {
      redirectTo: `${window.location.origin}/reset-password`,
    });
    expect(
      await screen.findByText(/If an account exists for asha@example.com/),
    ).toBeInTheDocument();
  });

  it("shows errors in Hindi when Hindi is selected", async () => {
    const user = userEvent.setup();
    renderApp("/login");
    await user.click(await screen.findByRole("button", { name: "हिन्दी" }));
    await user.click(screen.getByRole("button", { name: "आगे बढ़ें" }));
    expect(screen.getByText("अपना ईमेल पता लिखें।")).toBeInTheDocument();
  });
});
