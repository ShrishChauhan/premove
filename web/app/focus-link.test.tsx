import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { FocusLink } from "@/app/focus-link";
import { getFocus } from "@/lib/focus/api";

vi.mock("@/lib/focus/api", async (actual) => ({
  ...(await actual<typeof import("@/lib/focus/api")>()),
  getFocus: vi.fn(),
}));

afterEach(cleanup);
beforeEach(() => vi.resetAllMocks());

function renderLinks() {
  return render(
    <FocusLink>
      <a href="/session">Today&apos;s session</a>
    </FocusLink>,
  );
}

function linkNames() {
  return screen.getAllByRole("link").map((link) => link.textContent);
}

test("due puts the check-in link above the session link", async () => {
  vi.mocked(getFocus).mockResolvedValue({ ok: true, status: { due: true, active: null } });
  renderLinks();
  const link = await screen.findByRole("link", { name: "Weekly check-in" });
  expect(link.getAttribute("href")).toBe("/focus");
  expect(linkNames()).toEqual(["Weekly check-in", "Today's session"]);
});

test("an active focus shows its line under the session link", async () => {
  vi.mocked(getFocus).mockResolvedValue({
    ok: true,
    status: {
      due: false,
      active: { kind: "conversion", label: "Convert winning positions", ends_on: "2026-12-08" },
    },
  });
  renderLinks();
  const name = "Focus: Convert winning positions, until Tue Dec 8";
  const link = await screen.findByRole("link", { name });
  expect(link.getAttribute("href")).toBe("/focus");
  expect(linkNames()).toEqual(["Today's session", name]);
});

test("loading reserves the line under the session link", () => {
  vi.mocked(getFocus).mockReturnValue(new Promise(() => {}));
  renderLinks();
  expect(screen.getByTestId("focus-link-pending")).toBeTruthy();
  expect(linkNames()).toEqual(["Today's session"]);
});

test.each(["error", "signed-out", "setup"] as const)("%s shows no focus link", async (result) => {
  vi.mocked(getFocus).mockResolvedValue(result);
  renderLinks();
  await vi.waitFor(() => expect(screen.queryByTestId("focus-link-pending")).toBeNull());
  expect(linkNames()).toEqual(["Today's session"]);
});
