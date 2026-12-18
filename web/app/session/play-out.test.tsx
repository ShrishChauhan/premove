import type { Eval, Line } from "@premove/chess-core";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { PlayOutStep } from "@/app/session/play-out";
import type { Maia, MaiaResult } from "@/lib/maia/client";
import type { ItemEngine } from "@/lib/session/engine";

const mate = (value: number): Eval => ({ kind: "mate", mate: value });
const line = (value: Eval, pv: string[]): Line => ({ uci: pv[0] ?? "", eval: value, pv });

// White mates with Qxf7.
const SCHOLAR = "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4";

afterEach(cleanup);

function fakeEngine(): ItemEngine {
  return {
    searchItem: vi.fn(async () => []),
    searchThreat: vi.fn(async () => undefined),
    searchAfter: vi.fn(async () => []),
    threatAfter: vi.fn(async () => undefined),
    searchDeep: vi.fn(async () => [line(mate(1), ["h5f7"])]),
    timings: [],
  };
}

function fakeMaia(result: MaiaResult) {
  const maia: Maia = { predict: vi.fn(async () => result), close: vi.fn() };
  return { maia, get: () => maia };
}

const OK: MaiaResult = { status: "ok", moves: [{ uci: "a7a6", p: 0.6 }], ms: 1 };

function square(name: string): HTMLElement {
  return screen.getByRole("button", { name: new RegExp(`^${name}( |,|$)`) });
}

function play(uci: string) {
  fireEvent.click(square(uci.slice(0, 2)));
  fireEvent.click(square(uci.slice(2, 4)));
}

function renderStep(result: MaiaResult = OK) {
  const onDone = vi.fn();
  const engine = fakeEngine();
  const { maia, get } = fakeMaia(result);
  render(<PlayOutStep fen={SCHOLAR} elo={1500} engine={engine} onDone={onDone} maia={get} />);
  return { onDone, engine, maia };
}

test("offers the step and Not now declines it", () => {
  const { onDone, engine } = renderStep();
  expect(screen.getByTestId("play-out-step").textContent).toMatch(/^Play up to 8 moves/);
  fireEvent.click(screen.getByRole("button", { name: "Not now" }));
  expect(onDone).toHaveBeenCalledWith({ outcome: "declined", moves: 0 });
  expect(engine.searchDeep).not.toHaveBeenCalled();
});

test("the partner answers at the rating plus 200, then the user moves again", async () => {
  const { onDone, maia } = renderStep();
  fireEvent.click(screen.getByRole("button", { name: "Play it out" }));
  expect(screen.getByTestId("play-out-step").textContent).toBe("Your move, 1 of 8.");
  play("a2a3");
  await waitFor(() =>
    expect(screen.getByTestId("play-out-step").textContent).toBe("Your move, 2 of 8."),
  );
  expect(maia.predict).toHaveBeenCalledWith(expect.stringMatching(/ b /), 1700, 1500);
  expect(square("a6").getAttribute("aria-label")).toBe("a6 black pawn");
  expect(onDone).not.toHaveBeenCalled();
});

test("a game that ends scores the start, the end and the best line", async () => {
  const { onDone, engine, maia } = renderStep();
  fireEvent.click(screen.getByRole("button", { name: "Play it out" }));
  play("h5f7");
  const next = await screen.findByRole("button", { name: "Continue" });
  expect(screen.getByTestId("play-out-step").textContent).toBe(
    "You kept 100% win chance. Best play keeps 100%.",
  );
  fireEvent.click(next);
  expect(onDone).toHaveBeenCalledWith({
    outcome: "done",
    moves: 1,
    start_win: 100,
    end_win: 100,
    best_win: 100,
  });
  // Mate ends need no search. Only the start was searched.
  expect(engine.searchDeep).toHaveBeenCalledTimes(1);
  expect(maia.predict).not.toHaveBeenCalled();
});

test("Maia-2 with no answer ends the step as failed", async () => {
  const { onDone } = renderStep({ status: "unavailable", reason: "failed" });
  fireEvent.click(screen.getByRole("button", { name: "Play it out" }));
  play("a2a3");
  await waitFor(() => expect(onDone).toHaveBeenCalledWith({ outcome: "failed", moves: 1 }));
});
