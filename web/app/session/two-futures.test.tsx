import type { Eval, Line } from "@premove/chess-core";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { futuresText, TwoFuturesStep } from "@/app/session/two-futures";
import type { ItemEngine } from "@/lib/session/engine";

const cp = (value: number): Eval => ({ kind: "cp", cp: value });
const line = (value: Eval, pv: string[]): Line => ({ uci: pv[0] ?? "", eval: value, pv });

const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";

afterEach(cleanup);

function fakeEngine(deep: ItemEngine["searchDeep"]): ItemEngine {
  return {
    searchItem: vi.fn(async () => []),
    searchThreat: vi.fn(async () => undefined),
    searchAfter: vi.fn(async () => []),
    threatAfter: vi.fn(async () => undefined),
    searchDeep: vi.fn(deep),
    timings: [],
  };
}

// MultiPV 2 at the start, then the best line after f3.
const deep = async (fen: string): Promise<Line[]> =>
  fen === START
    ? [line(cp(30), ["e2e4", "e7e5"]), line(cp(20), ["d2d4", "d7d5"])]
    : [line(cp(-300), ["e7e5"])];

test("steps through the start, the game move line and the engine line", async () => {
  const onDone = vi.fn();
  const engine = fakeEngine(deep);
  render(<TwoFuturesStep fen={START} played="f2f3" engine={engine} onDone={onDone} />);
  const next = await screen.findByRole("button", { name: "Next move" });
  const status = screen.getByTestId("futures-step");
  expect(status.textContent).toBe("The position before your game move.");
  fireEvent.click(next);
  expect(status.textContent).toBe("Your game move, move 1 of 2: f3.");
  fireEvent.click(next);
  fireEvent.click(next);
  expect(status.textContent).toBe("The engine's line, move 1 of 2: e4.");
  fireEvent.click(next);
  expect(status.textContent).toMatch(
    /^The engine's line, move 2 of 2: e5\. The engine's line keeps/,
  );
  expect(status.textContent).toMatch(/Engine's line 53%\. Your game move 25%\.$/);
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  expect(onDone).toHaveBeenCalledTimes(1);
  expect(engine.searchDeep).toHaveBeenCalledWith(START, 2);
  expect(engine.searchDeep).toHaveBeenCalledWith(expect.stringMatching(/ b /), 1);
});

test("Show the result jumps to both win chances, then Continue ends the step", async () => {
  const onDone = vi.fn();
  render(<TwoFuturesStep fen={START} played="f2f3" engine={fakeEngine(deep)} onDone={onDone} />);
  fireEvent.click(await screen.findByRole("button", { name: "Show the result" }));
  expect(screen.getByTestId("futures-step").textContent).toMatch(
    /Engine's line 53%\. Your game move 25%\.$/,
  );
  // The jump ends nothing, so a player cannot leave without the result.
  expect(onDone).not.toHaveBeenCalled();
  expect(screen.queryByRole("button", { name: "Show the result" })).toBeNull();
  const next = screen.getByRole("button", { name: "Continue" });
  expect(document.activeElement).toBe(next);
  fireEvent.click(next);
  expect(onDone).toHaveBeenCalledTimes(1);
});

test("a failed search ends the step", async () => {
  const onDone = vi.fn();
  const engine = fakeEngine(async () => {
    throw new Error("engine failed");
  });
  render(<TwoFuturesStep fen={START} played="f2f3" engine={engine} onDone={onDone} />);
  await waitFor(() => expect(onDone).toHaveBeenCalledTimes(1));
});

test("the text says when the game move keeps as much", () => {
  const futures = { played: { moves: [], win: 50.2 }, best: { moves: [], win: 49.9 } };
  expect(futuresText(futures)).toBe(
    "Your game move keeps as much win chance. Engine's line 50%. Your game move 50%.",
  );
});
