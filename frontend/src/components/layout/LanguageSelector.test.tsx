import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { authState, renderApp } from "../../test/utils";

describe("LanguageSelector", () => {
  it("starts in English with English pressed", async () => {
    renderApp("/");
    expect(
      await screen.findByRole("heading", { name: "Breathe smarter this winter." }),
    ).toBeVisible();
    expect(screen.getByRole("button", { name: "English" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "हिन्दी" })).toHaveAttribute("aria-pressed", "false");
    expect(document.documentElement.lang).toBe("en");
  });

  it("switches the whole page to Hindi instantly and remembers it", async () => {
    const user = userEvent.setup();
    renderApp("/");
    await screen.findByRole("heading", { level: 1 });

    await user.click(screen.getByRole("button", { name: "हिन्दी" }));

    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      "इस सर्दी, समझदारी से साँस लें।",
    );
    expect(
      screen.getByRole("link", { name: "परिवार की योजना के लिए साइन इन करें" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("group", { name: "भाषा" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "हिन्दी" })).toHaveAttribute("aria-pressed", "true");
    expect(document.documentElement.lang).toBe("hi");
    expect(window.localStorage.getItem("vaayora.language")).toBe("hi");
  });

  it("switches back to English", async () => {
    const user = userEvent.setup();
    renderApp("/");
    await screen.findByRole("heading", { level: 1 });
    await user.click(screen.getByRole("button", { name: "हिन्दी" }));
    await user.click(screen.getByRole("button", { name: "English" }));
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      "Breathe smarter this winter.",
    );
    expect(document.documentElement.lang).toBe("en");
  });

  it("translates the signed-in navigation too", async () => {
    const user = userEvent.setup();
    renderApp("/", authState("signedIn"));
    await screen.findByRole("navigation", { name: "Main" });
    await user.click(screen.getByRole("button", { name: "हिन्दी" }));
    expect(screen.getByRole("navigation", { name: "मुख्य" })).toBeInTheDocument();
    for (const label of ["डैशबोर्ड", "परिवार", "सहायक", "प्रभाव"]) {
      expect(screen.getAllByRole("link", { name: label }).length).toBeGreaterThan(0);
    }
  });
});
