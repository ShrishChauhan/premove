import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { Board } from "@/app/session/board";

const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
// White pawn on e7, e8 empty, kings on a2 and e1.
const PROMOTE = "8/4P3/8/8/8/8/k7/4K3 w - - 0 1";

afterEach(cleanup);

function square(name: string): HTMLElement {
  return screen.getByRole("button", { name: new RegExp(`^${name}( |$)`) });
}

function squares(): HTMLElement[] {
  return screen.getAllByRole("button", { name: /^[a-h][1-8]( |$)/ });
}

test("white orientation shows 64 squares with a8 first", () => {
  render(<Board fen={START} orientation="white" onMove={() => {}} />);
  const all = squares();
  expect(all).toHaveLength(64);
  expect(all[0]?.getAttribute("aria-label")).toBe("a8 black rook");
  expect(all[0]?.textContent).toBe("r");
  expect(all[63]?.getAttribute("aria-label")).toBe("h1 white rook");
});

test("black orientation shows h1 first", () => {
  render(<Board fen={START} orientation="black" onMove={() => {}} />);
  const all = squares();
  expect(all[0]?.getAttribute("aria-label")).toBe("h1 white rook");
  expect(all[0]?.textContent).toBe("R");
  expect(all[63]?.getAttribute("aria-label")).toBe("a8 black rook");
});

test("tapping a piece and then a legal target sends the move", () => {
  const onMove = vi.fn();
  render(<Board fen={START} orientation="white" onMove={onMove} />);
  fireEvent.click(square("e2"));
  expect(square("e2").getAttribute("aria-pressed")).toBe("true");
  fireEvent.click(square("e4"));
  expect(onMove).toHaveBeenCalledWith("e2e4");
});

test("tapping an opponent piece selects nothing", () => {
  const onMove = vi.fn();
  render(<Board fen={START} orientation="white" onMove={onMove} />);
  fireEvent.click(square("e7"));
  expect(squares().some((s) => s.getAttribute("aria-pressed") === "true")).toBe(false);
  fireEvent.click(square("e5"));
  expect(onMove).not.toHaveBeenCalled();
});

test("tapping another own piece reselects", () => {
  const onMove = vi.fn();
  render(<Board fen={START} orientation="white" onMove={onMove} />);
  fireEvent.click(square("e2"));
  fireEvent.click(square("d2"));
  expect(square("e2").getAttribute("aria-pressed")).toBe("false");
  expect(square("d2").getAttribute("aria-pressed")).toBe("true");
  fireEvent.click(square("d4"));
  expect(onMove).toHaveBeenCalledWith("d2d4");
});

test("tapping a square that is not a target clears the selection", () => {
  const onMove = vi.fn();
  render(<Board fen={START} orientation="white" onMove={onMove} />);
  fireEvent.click(square("e2"));
  fireEvent.click(square("e5"));
  expect(square("e2").getAttribute("aria-pressed")).toBe("false");
  expect(onMove).not.toHaveBeenCalled();
});

test("a pawn move to the last rank opens the picker and sends the piece", () => {
  const onMove = vi.fn();
  render(<Board fen={PROMOTE} orientation="white" onMove={onMove} />);
  fireEvent.click(square("e7"));
  fireEvent.click(square("e8"));
  expect(onMove).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Knight" }));
  expect(onMove).toHaveBeenCalledWith("e7e8n");
  expect(screen.queryByRole("button", { name: "Knight" })).toBeNull();
});

test("cancel in the picker sends nothing", () => {
  const onMove = vi.fn();
  render(<Board fen={PROMOTE} orientation="white" onMove={onMove} />);
  fireEvent.click(square("e7"));
  fireEvent.click(square("e8"));
  for (const name of ["Queen", "Rook", "Bishop", "Knight"]) {
    expect(screen.getByRole("button", { name })).toBeDefined();
  }
  fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
  expect(onMove).not.toHaveBeenCalled();
  expect(screen.queryByRole("button", { name: "Queen" })).toBeNull();
});

test("a disabled board sends nothing", () => {
  const onMove = vi.fn();
  render(<Board fen={START} orientation="white" disabled onMove={onMove} />);
  fireEvent.click(square("e2"));
  fireEvent.click(square("e4"));
  expect(onMove).not.toHaveBeenCalled();
});

test("a board with no onMove is read-only", () => {
  render(<Board fen={START} orientation="white" />);
  fireEvent.click(square("e2"));
  expect(square("e2").getAttribute("aria-pressed")).toBe("false");
});

test("the last move marks its two squares", () => {
  const after = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1";
  render(<Board fen={after} orientation="white" lastMove="e2e4" />);
  expect(square("e2").dataset.lastMove).toBe("true");
  expect(square("e4").dataset.lastMove).toBe("true");
  expect(square("d4").dataset.lastMove).toBeUndefined();
});
