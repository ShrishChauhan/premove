import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { Board } from "@/app/session/board";

const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
// White pawn on e7, e8 empty, kings on a2 and e1.
const PROMOTE = "8/4P3/8/8/8/8/k7/4K3 w - - 0 1";
// After 1. e4 d5: exd5 captures.
const CAPTURE = "rnbqkbnr/ppp1pppp/8/3p4/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2";
// After 1. e4 d5 2. e5 f5: exf6 en passant lands on an empty square.
const EN_PASSANT = "rnbqkbnr/ppp1p1pp/8/3pPp2/8/8/PPPP1PPP/RNBQKBNR w KQkq f6 0 3";
// Fool's mate: the white king on e1 is in check.
const CHECKED = "rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3";

afterEach(cleanup);

function square(name: string): HTMLElement {
  return screen.getByRole("button", { name: new RegExp(`^${name}( |,|$)`) });
}

function squares(): HTMLElement[] {
  return screen.getAllByRole("button", { name: /^[a-h][1-8]( |$)/ });
}

test("white orientation shows 64 squares with a8 first", () => {
  render(<Board fen={START} orientation="white" onMove={() => {}} />);
  const all = squares();
  expect(all).toHaveLength(64);
  expect(all[0]?.getAttribute("aria-label")).toBe("a8 black rook");
  expect(all[0]?.dataset.piece).toBe("r");
  expect(all[63]?.getAttribute("aria-label")).toBe("h1 white rook");
});

test("black orientation shows h1 first", () => {
  render(<Board fen={START} orientation="black" onMove={() => {}} />);
  const all = squares();
  expect(all[0]?.getAttribute("aria-label")).toBe("h1 white rook");
  expect(all[0]?.dataset.piece).toBe("R");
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

function targets(): Record<string, string> {
  return Object.fromEntries(
    squares()
      .filter((s) => s.dataset.target)
      .map((s) => [s.getAttribute("aria-label")?.slice(0, 2) ?? "", s.dataset.target ?? ""]),
  );
}

test("each piece shows its image and FEN letter, empty squares show none", () => {
  render(<Board fen={START} orientation="white" onMove={() => {}} />);
  const rook = square("a1");
  expect(rook.dataset.piece).toBe("R");
  expect(rook.querySelector("img")?.getAttribute("src")).toBe("/pieces/wR.svg");
  expect(square("e7").querySelector("img")?.getAttribute("src")).toBe("/pieces/bP.svg");
  expect(square("e4").dataset.piece).toBeUndefined();
  expect(square("e4").querySelector("img")).toBeNull();
});

test("square names stay plain after the image swap", () => {
  render(<Board fen={START} orientation="white" onMove={() => {}} />);
  const pawn = screen.getByRole("button", { name: "e2 white pawn" });
  expect(pawn.querySelector("img")?.getAttribute("alt")).toBe("");
  expect(screen.getByRole("button", { name: "e4" })).toBeDefined();
});

test("each square has a shade and a1 is dark", () => {
  render(<Board fen={START} orientation="white" onMove={() => {}} />);
  expect(square("a1").dataset.shade).toBe("dark");
  expect(square("h1").dataset.shade).toBe("light");
  expect(square("a8").dataset.shade).toBe("light");
  expect(square("e4").dataset.shade).toBe("light");
  expect(squares().filter((s) => s.dataset.shade === "dark")).toHaveLength(32);
});

test("coordinates sit on the left file and the bottom rank, hidden from screen readers", () => {
  render(<Board fen={START} orientation="black" onMove={() => {}} />);
  // Black at the bottom: h is the left file and rank 8 the bottom rank.
  const coords = (name: string) =>
    Array.from(square(name).querySelectorAll("[aria-hidden='true']"), (e) => e.textContent);
  expect(coords("h1")).toEqual(["1"]);
  expect(coords("h8")).toEqual(["8", "h"]);
  expect(coords("a8")).toEqual(["a"]);
  expect(coords("d4")).toEqual([]);
});

test("picking a piece marks its legal targets", () => {
  render(<Board fen={START} orientation="white" onMove={() => {}} />);
  expect(targets()).toEqual({});
  fireEvent.click(square("e2"));
  expect(targets()).toEqual({ e3: "move", e4: "move" });
});

test("a target with an enemy piece is a capture", () => {
  render(<Board fen={CAPTURE} orientation="white" onMove={() => {}} />);
  fireEvent.click(square("e4"));
  expect(targets()).toEqual({ d5: "capture", e5: "move" });
});

test("an en passant target (flag e) is a capture though its square is empty", () => {
  render(<Board fen={EN_PASSANT} orientation="white" onMove={() => {}} />);
  fireEvent.click(square("e5"));
  expect(targets()).toEqual({ e6: "move", f6: "capture" });
});

test("a read-only board marks no targets", () => {
  render(<Board fen={START} orientation="white" />);
  fireEvent.click(square("e2"));
  expect(targets()).toEqual({});
});

test("the king of the side to move in check is marked", () => {
  render(<Board fen={CHECKED} orientation="white" />);
  expect(square("e1").dataset.check).toBe("true");
  expect(squares().filter((s) => s.dataset.check)).toHaveLength(1);
});

test("no square is marked when nobody is in check", () => {
  render(<Board fen={START} orientation="white" onMove={() => {}} />);
  expect(squares().filter((s) => s.dataset.check)).toHaveLength(0);
});

test("hint marks set data-hint and end the square label in marked", () => {
  render(<Board fen={START} orientation="white" hinted={["g1", "f3"]} />);
  expect(square("g1").dataset.hint).toBe("true");
  expect(square("g1").getAttribute("aria-label")).toBe("g1 white knight, marked");
  expect(square("f3").getAttribute("aria-label")).toBe("f3, marked");
  expect(square("e2").dataset.hint).toBeUndefined();
});

test("a ghost draws one faint piece on its square and joins its label", () => {
  const ghost = { square: "f3", side: "w" as const, letter: "N", label: "ghost white knight" };
  render(<Board fen={START} orientation="white" ghost={ghost} />);
  const f3 = square("f3");
  expect(f3.getAttribute("aria-label")).toBe("f3, ghost white knight");
  expect(f3.dataset.ghost).toBe("true");
  expect(f3.querySelector("img.board-ghost")?.getAttribute("src")).toBe("/pieces/wN.svg");
  expect(document.querySelectorAll("[data-ghost]")).toHaveLength(1);
});
