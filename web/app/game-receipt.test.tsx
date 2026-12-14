import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { GameReceipt, receiptHeader } from "@/app/game-receipt";
import { type GameReceipt as Receipt, getReceipt } from "@/lib/focus/receipt";
import { FOCUS_CUE } from "@/lib/session/focus";

vi.mock("@/lib/focus/receipt", () => ({ getReceipt: vi.fn() }));

afterEach(cleanup);
beforeEach(() => vi.resetAllMocks());

const RECEIPT: Receipt = {
  played_at: "2026-12-10T18:00:00Z",
  speed: "blitz",
  color: "white",
  outcome: "held",
  move_number: 14,
  move_uci: "f3d4",
  fen: "4k3/8/8/8/3Np3/8/8/4K3 b - - 1 1",
  text: "Move 14. Your knight on f3 was under attack. You played Nd4 and left no piece loose.",
  sample: "In your last game, it came up once. Held: 1 of 1.",
};

test("a held receipt shows the move, the outcome and the sample", async () => {
  vi.mocked(getReceipt).mockResolvedValue(RECEIPT);
  render(<GameReceipt />);
  const card = await screen.findByTestId("game-receipt");
  expect(screen.getByTestId("receipt-outcome").textContent).toBe("Held");
  expect(card.textContent).toContain(RECEIPT.text);
  expect(card.textContent).toContain(RECEIPT.sample);
  expect(card.textContent).toContain("Game receipt");
});

test("a held receipt gives no next step", async () => {
  vi.mocked(getReceipt).mockResolvedValue(RECEIPT);
  render(<GameReceipt />);
  await screen.findByTestId("game-receipt");
  expect(screen.queryByTestId("receipt-next")).toBeNull();
});

test("a missed receipt says Not yet and gives the cue as the next step", async () => {
  vi.mocked(getReceipt).mockResolvedValue({ ...RECEIPT, outcome: "missed" });
  render(<GameReceipt />);
  expect((await screen.findByTestId("receipt-outcome")).textContent).toBe("Not yet");
  expect(screen.getByTestId("receipt-next").textContent).toBe(
    `Next game: ${FOCUS_CUE.when} ${FOCUS_CUE.then}`,
  );
});

test("no receipt shows nothing", async () => {
  vi.mocked(getReceipt).mockResolvedValue(null);
  const { container } = render(<GameReceipt />);
  await vi.waitFor(() => expect(getReceipt).toHaveBeenCalled());
  expect(container.innerHTML).toBe("");
});

test("the header names the speed and the day", () => {
  expect(receiptHeader({ ...RECEIPT, played_at: "2026-12-10T12:00:00Z" })).toBe("Blitz · Dec 10");
  expect(receiptHeader({ ...RECEIPT, speed: "ultra_bullet" })).toMatch(/^Ultra bullet · /);
});
