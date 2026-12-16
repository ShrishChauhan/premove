import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, expect, test, vi } from "vitest";

import { Refutation } from "@/app/session/refutation";

// After 1. e4: the line answers 1... e5 2. Nf3.
const AFTER_E4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1";
const PV = ["e7e5", "g1f3"];

afterEach(cleanup);

function shownMoves(): string[] {
  const list = screen.getByRole("list", { name: "Refutation moves" });
  return Array.from(list.querySelectorAll("li"), (li) => li.textContent ?? "");
}

test("no ply shows at first", () => {
  render(<Refutation fen={AFTER_E4} pv={PV} orientation="white" onRetry={() => {}} />);
  expect(screen.getByRole("heading", { name: "Why not my move" })).toBeDefined();
  expect(shownMoves()).toEqual([]);
  expect(screen.getByRole("button", { name: "e4 white pawn" })).toBeDefined();
});

test("each tap shows one more move and Next disables at the end", () => {
  render(<Refutation fen={AFTER_E4} pv={PV} orientation="white" onRetry={() => {}} />);
  const next = screen.getByRole("button", { name: "Next move" });
  fireEvent.click(next);
  expect(shownMoves()).toEqual(["e5"]);
  expect(screen.getByRole("button", { name: "e5 black pawn" })).toBeDefined();
  fireEvent.click(next);
  expect(shownMoves()).toEqual(["e5", "Nf3"]);
  expect(screen.getByRole("button", { name: "f3 white knight" })).toBeDefined();
  expect((next as HTMLButtonElement).disabled).toBe(true);
});

test("Try again calls onRetry at any time", () => {
  const onRetry = vi.fn();
  render(<Refutation fen={AFTER_E4} pv={PV} orientation="white" onRetry={onRetry} />);
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(onRetry).toHaveBeenCalledTimes(1);
});

test("a step that gives check marks the checked king", () => {
  // After 1. e4 f5: the line answers 2. Qh5+.
  const fen = "rnbqkbnr/ppppp1pp/8/5p2/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2";
  render(<Refutation fen={fen} pv={["d1h5"]} orientation="white" onRetry={() => {}} />);
  const king = () => screen.getByRole("button", { name: "e8 black king" });
  expect(king().dataset.check).toBeUndefined();
  fireEvent.click(screen.getByRole("button", { name: "Next move" }));
  expect(king().dataset.check).toBe("true");
});

// Design row D3: the predict arm asks for the punishment before the line.

function Asking(props: { onPunish?: (uci?: string) => void }) {
  const [ask, setAsk] = useState(true);
  return (
    <Refutation
      fen={AFTER_E4}
      pv={PV}
      orientation="white"
      onRetry={() => {}}
      ask={ask}
      onPunish={(uci) => {
        props.onPunish?.(uci);
        setAsk(false);
      }}
    />
  );
}

test("the ask shows a playable board and no line yet", () => {
  render(<Asking />);
  expect(screen.getByRole("heading", { name: "Find the punishment" })).toBeDefined();
  expect(
    screen.getByText("That move can be punished. Play your opponent's best reply."),
  ).toBeDefined();
  expect(screen.queryByRole("list", { name: "Refutation moves" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
});

test("a played reply goes to the line with its first move shown", () => {
  const onPunish = vi.fn();
  render(<Asking onPunish={onPunish} />);
  fireEvent.click(screen.getByRole("button", { name: "d7 black pawn" }));
  fireEvent.click(screen.getByRole("button", { name: /^d5/ }));
  expect(onPunish).toHaveBeenCalledWith("d7d5");
  expect(screen.getByRole("heading", { name: "Why not my move" })).toBeDefined();
  expect(shownMoves()).toEqual(["e5"]);
  expect(screen.getByRole("button", { name: "e5 black pawn" })).toBeDefined();
});

test("Show it gives up and shows the first move", () => {
  const onPunish = vi.fn();
  render(<Asking onPunish={onPunish} />);
  fireEvent.click(screen.getByRole("button", { name: "Show it" }));
  expect(onPunish).toHaveBeenCalledWith(undefined);
  expect(shownMoves()).toEqual(["e5"]);
});

test("the show arm has no ask", () => {
  render(<Refutation fen={AFTER_E4} pv={PV} orientation="white" onRetry={() => {}} />);
  expect(screen.queryByRole("heading", { name: "Find the punishment" })).toBeNull();
  expect(shownMoves()).toEqual([]);
});
