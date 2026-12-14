import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { growthLine, WeekJourney } from "@/app/week-journey";
import { getWeek, type WeekRhythm } from "@/lib/session/week";

vi.mock("@/lib/session/week", async (actual) => ({
  ...(await actual<typeof import("@/lib/session/week")>()),
  getWeek: vi.fn(),
}));

afterEach(cleanup);
beforeEach(() => vi.resetAllMocks());

const WEEK: WeekRhythm = {
  week_start: "2026-11-23",
  hops: 2,
  target: 4,
  weeks_kept: 0,
  fresh_start: false,
  solved: 0,
};

async function show(week: Partial<WeekRhythm>) {
  vi.mocked(getWeek).mockResolvedValue({ ok: true, week: { ...WEEK, ...week } });
  render(<WeekJourney />);
  return screen.findByTestId("week-journey");
}

test("the board shows hops of target and the knight on its square", async () => {
  const card = await show({});
  expect(screen.getByRole("img").getAttribute("aria-label")).toBe(
    "Knight journey: 2 of 4 sessions this week",
  );
  expect(card.querySelector('[data-square="b2"]')?.textContent).toBe("2 of 4");
  expect(card.querySelector("[data-knight]")?.getAttribute("data-knight")).toBe("c1");
  const lit = [...card.querySelectorAll("[data-lit]")].map((el) => el.getAttribute("data-square"));
  expect(lit).toEqual(["b3", "c1"]);
  expect(screen.getByText("Each session moves your knight one hop.")).toBeTruthy();
  expect(screen.queryByText(/Weeks kept/)).toBeNull();
  expect(screen.queryByText(/solved/)).toBeNull();
});

test("solved positions show as the growth line", async () => {
  await show({ solved: 6 });
  expect(screen.getByText("This week: 6 positions solved.")).toBeTruthy();
});

test("the growth line counts one position in the singular", () => {
  expect(growthLine(1)).toBe("This week: 1 position solved.");
});

test("a short last week shows the fresh-start line", async () => {
  await show({ hops: 0, fresh_start: true, weeks_kept: 2 });
  expect(
    screen.getByText("New week, fresh start. Each session moves your knight one hop."),
  ).toBeTruthy();
  expect(screen.getByText("Weeks kept: 2")).toBeTruthy();
});

test("a kept week says an extra session is one more hop", async () => {
  await show({ hops: 5, weeks_kept: 1 });
  expect(screen.getByText("Week kept. An extra session is one more hop.")).toBeTruthy();
  expect(screen.getByText("Weeks kept: 1")).toBeTruthy();
});

test("a new week hops from nowhere, so the knight has no start offset", async () => {
  const card = await show({ hops: 0 });
  expect(card.querySelector("[data-knight]")?.classList.contains("wk-hop")).toBe(false);
});

test("loading reserves the card height", () => {
  vi.mocked(getWeek).mockReturnValue(new Promise(() => {}));
  render(<WeekJourney />);
  expect(screen.getByTestId("week-journey-pending")).toBeTruthy();
});

test.each(["error", "signed-out", "setup"] as const)("%s shows no card", async (result) => {
  vi.mocked(getWeek).mockResolvedValue(result);
  render(<WeekJourney />);
  await vi.waitFor(() => expect(screen.queryByTestId("week-journey-pending")).toBeNull());
  expect(screen.queryByTestId("week-journey")).toBeNull();
});
