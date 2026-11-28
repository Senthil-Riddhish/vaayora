import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const NAME = "VITE_PRIVACY_CONTACT_EMAIL";

/** The address is read once when the module loads, so each case loads it fresh. */
async function renderWith(value: string) {
  vi.stubEnv(NAME, value);
  vi.resetModules();
  const { PrivacyContact } = await import("./PrivacyContact");
  return render(<PrivacyContact />);
}

describe("PrivacyContact", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it("shows the contact line with a mail link when an address is set", async () => {
    await renderWith("  privacy@example.org ");
    expect(screen.getByText(/Questions about your data:/)).toBeVisible();
    expect(screen.getByRole("link", { name: "privacy@example.org" })).toHaveAttribute(
      "href",
      "mailto:privacy@example.org",
    );
  });

  it.each(["", "not-an-email", "a@b", "two words@example.org"])(
    "shows nothing for %j",
    async (value) => {
      const { container } = await renderWith(value);
      expect(container).toBeEmptyDOMElement();
    },
  );
});
