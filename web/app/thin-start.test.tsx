import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { BAR_STEPS, ThinStart } from "@/app/thin-start";
import { getStart, type ThinStart as Start } from "@/lib/focus/start";

vi.mock("@/lib/focus/start", () => ({ getStart: vi.fn() }));

afterEach(cleanup);
beforeEach(() => vi.resetAllMocks());

const START: Start = {
  games: 2,
  left: 3,
  bar: "3 more games and they lead every session.",
  moment: {
    played_at: "2026-12-10T18:00:00Z",
    speed: "blitz",
    color: "white",
    outcome: "held",
    move_number: 14,
    move_uci: "f3d4",
    fen: "4k3/8/8/8/3Np3/8/8/4K3 b - - 1 1",
    text: "Move 14. Your knight on f3 was under attack. You played Nd4 and left no piece loose.",
    sample: "In your last 2 games, it came up 2 times. Held: 1 of 2.",
  },
};

test("the start leads with the moment, then the bank label, then the bar", async () => {
  vi.mocked(getStart).mockResolvedValue(START);
  render(<ThinStart />);
  const card = await screen.findByTestId("thin-start");

  const text = card.textContent ?? "";
  expect(screen.getByTestId("start-outcome").textContent).toBe("Held");
  expect(text).toContain("From your games");
  expect(text).toContain(START.moment?.text);
  expect(text).toContain(START.moment?.sample);
  expect(text.indexOf(START.moment?.text ?? "")).toBeLessThan(text.indexOf("Positions like yours"));
  expect(text.indexOf("Positions like yours")).toBeLessThan(text.indexOf(START.bar));
  expect(text).not.toMatch(/enough/i);
});

test("the bar fills one step per imported game", async () => {
  vi.mocked(getStart).mockResolvedValue(START);
  render(<ThinStart />);

  const bar = await screen.findByRole("img", { name: "2 of 5 games" });
  const steps = Array.from(bar.children);
  expect(steps).toHaveLength(BAR_STEPS);
  expect(steps.map((step) => step.getAttribute("data-filled"))).toEqual([
    "true",
    "true",
    "false",
    "false",
    "false",
  ]);
});

test("a missed moment says Not yet", async () => {
  const moment = START.moment ? { ...START.moment, outcome: "missed" as const } : null;
  vi.mocked(getStart).mockResolvedValue({ ...START, moment });
  render(<ThinStart />);
  expect((await screen.findByTestId("start-outcome")).textContent).toBe("Not yet");
});

test("with no moment the label and the bar show alone", async () => {
  vi.mocked(getStart).mockResolvedValue({ ...START, games: 0, moment: null });
  render(<ThinStart />);
  const card = await screen.findByTestId("thin-start");
  expect(card.textContent).not.toContain("From your games");
  expect(card.textContent).toContain("Positions like yours");
  expect(screen.getByRole("img", { name: "0 of 5 games" })).toBeTruthy();
});

test("no start shows nothing", async () => {
  vi.mocked(getStart).mockResolvedValue(null);
  const { container } = render(<ThinStart />);
  await vi.waitFor(() => expect(getStart).toHaveBeenCalled());
  expect(container.innerHTML).toBe("");
});
