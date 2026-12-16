import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { EndCard } from "@/app/session/end-card";
import type { EndCard as EndCardData } from "@/lib/session/end-card";
import { getWeek } from "@/lib/session/week";

vi.mock("@/lib/session/week", async (actual) => ({
  ...(await actual<typeof import("@/lib/session/week")>()),
  getWeek: vi.fn(),
}));

afterEach(cleanup);
beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(getWeek).mockResolvedValue({
    ok: true,
    week: {
      week_start: "2026-12-14",
      hops: 3,
      target: 4,
      weeks_kept: 0,
      fresh_start: false,
      solved: 5,
    },
  });
});

const QUESTION = "Move 5 of a recent game. A quiet move was better than yours. Can you find it?";
const EPD = "4k3/8/8/8/8/8/4P3/4K3 b - -";

function show(card: EndCardData | null, rate = vi.fn().mockResolvedValue(true)) {
  const load = vi.fn().mockResolvedValue(card);
  render(<EndCard sessionId="session-1" load={load} rate={rate} />);
  return load;
}

test("the card arm shows the knight hop, a hidden blurred board and the question", async () => {
  const load = show({ arm: "card", tomorrow: { epd: EPD, question: QUESTION }, ask_rating: false });

  expect((await screen.findByTestId("tomorrow-question")).textContent).toBe(QUESTION);
  expect(load).toHaveBeenCalledWith("session-1");
  expect(await screen.findByTestId("week-journey")).toBeTruthy();
  expect(screen.getByText("Tomorrow starts here")).toBeTruthy();
  const blurred = document.querySelector(".tomorrow-blur");
  expect(blurred?.getAttribute("aria-hidden")).toBe("true");
  expect(blurred?.hasAttribute("inert")).toBe(true);
  // Black to move, so the board shows Black at the bottom.
  expect(blurred?.querySelector("button")?.getAttribute("aria-label")).toBe("h1");
});

test("the card arm with no position shows the knight hop only", async () => {
  show({ arm: "card", tomorrow: null, ask_rating: false });

  expect(await screen.findByTestId("week-journey")).toBeTruthy();
  expect(screen.queryByTestId("tomorrow-question")).toBeNull();
});

test.each([
  ["the plain arm", { arm: "plain", tomorrow: null, ask_rating: false } as const],
  ["no end card", null],
])("%s shows nothing", async (_name, card) => {
  const load = show(card);

  await waitFor(() => expect(load).toHaveBeenCalled());
  expect(screen.queryByTestId("end-card")).toBeNull();
  expect(getWeek).not.toHaveBeenCalled();
});

test("the plain arm asks for a rating, and one tap saves it", async () => {
  const rate = vi.fn().mockResolvedValue(true);
  show({ arm: "plain", tomorrow: null, ask_rating: true }, rate);

  const group = await screen.findByRole("group", { name: "How was today's session?" });
  expect(screen.queryByTestId("week-journey")).toBeNull();
  fireEvent.click(within(group).getByRole("button", { name: "Hard" }));

  expect(await screen.findByText("Thanks.")).toBeTruthy();
  expect(rate).toHaveBeenCalledWith("session-1", "hard");
  expect(screen.queryByRole("group", { name: "How was today's session?" })).toBeNull();
});

test("a failed save keeps the rating buttons", async () => {
  show({ arm: "card", tomorrow: null, ask_rating: true }, vi.fn().mockResolvedValue(false));

  fireEvent.click(await screen.findByRole("button", { name: "Good" }));

  expect(await screen.findByText("Could not save that.")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Good" })).toBeTruthy();
});
