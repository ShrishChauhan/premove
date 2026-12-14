import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { TodayFocus } from "@/app/today-focus";
import { getTodayFocus, pickTodayFocus, type TodayFocus as Offer } from "@/lib/focus/today";

vi.mock("@/lib/focus/today", () => ({ getTodayFocus: vi.fn(), pickTodayFocus: vi.fn() }));

afterEach(cleanup);
beforeEach(() => vi.resetAllMocks());

const REASON =
  "In your last 12 games, a check, capture or promotion was better than your move 5 times.";
const CHOICE: Offer = {
  day: "2026-12-15",
  arm: "choice",
  pick: { kind: "better_move", label: "Find forcing moves" },
  other: { kind: "which_blunder", label: "Spot blunders before you play" },
  reason: REASON,
  chosen: null,
};
const ASSIGNED: Offer = { ...CHOICE, arm: "assigned", chosen: "better_move" };

function themes() {
  return screen.getAllByRole("button");
}

test("the choice arm shows both themes with the coach's pick and its reason", async () => {
  vi.mocked(getTodayFocus).mockResolvedValue(CHOICE);
  render(<TodayFocus />);
  await screen.findByTestId("today-focus");
  const [pick, other] = themes();
  expect(pick?.textContent).toBe("Find forcing movesCoach's pick");
  expect(other?.textContent).toBe("Spot blunders before you play");
  expect(screen.getByTestId("today-focus-reason").textContent).toBe(REASON);
  expect(themes().every((button) => button.getAttribute("aria-pressed") === "false")).toBe(true);
});

test("a tap saves the theme and marks it pressed", async () => {
  vi.mocked(getTodayFocus).mockResolvedValue(CHOICE);
  vi.mocked(pickTodayFocus).mockResolvedValue({ ...CHOICE, chosen: "which_blunder" });
  render(<TodayFocus />);
  await screen.findByTestId("today-focus");
  fireEvent.click(screen.getByRole("button", { name: "Spot blunders before you play" }));
  await waitFor(() => expect(themes()[1]?.getAttribute("aria-pressed")).toBe("true"));
  expect(pickTodayFocus).toHaveBeenCalledWith("which_blunder");
  expect(themes()[0]?.getAttribute("aria-pressed")).toBe("false");
});

test("a failed save says so and keeps the offer", async () => {
  vi.mocked(getTodayFocus).mockResolvedValue(CHOICE);
  vi.mocked(pickTodayFocus).mockResolvedValue(null);
  render(<TodayFocus />);
  await screen.findByTestId("today-focus");
  fireEvent.click(screen.getByRole("button", { name: /Find forcing moves/ }));
  await screen.findByTestId("today-focus-error");
  expect(themes()).toHaveLength(2);
});

test("the assigned arm shows the pick and its reason, with no buttons", async () => {
  vi.mocked(getTodayFocus).mockResolvedValue(ASSIGNED);
  render(<TodayFocus />);
  const card = await screen.findByTestId("today-focus");
  expect(card.textContent).toContain("Find forcing moves");
  expect(card.textContent).toContain("Coach's pick");
  expect(card.textContent).not.toContain("Spot blunders");
  expect(screen.getByTestId("today-focus-reason").textContent).toBe(REASON);
  expect(screen.queryAllByRole("button")).toHaveLength(0);
});

test("no offer shows nothing", async () => {
  vi.mocked(getTodayFocus).mockResolvedValue(null);
  const { container } = render(<TodayFocus />);
  await waitFor(() => expect(getTodayFocus).toHaveBeenCalled());
  expect(container.innerHTML).toBe("");
});
