import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { LeakBoard } from "@/app/report/leak-board";

// The golden report leak position: Black to move, the user plays Black.
const FEN = "2k4r/pp3ppp/2p1p3/2Pr4/1R3q2/P7/2P1QPPP/5RK1 b - - 1 20";

afterEach(cleanup);

function squares() {
  return screen.getByRole("img").querySelectorAll("[data-square]");
}

function pieceOn(square: string) {
  const cell = screen.getByRole("img").querySelector(`[data-square="${square}"]`);
  return cell?.querySelector("img")?.getAttribute("src") ?? null;
}

test("draws 64 squares with the pieces of the position", () => {
  render(<LeakBoard fen={FEN} color="black" />);
  expect(squares()).toHaveLength(64);
  expect(pieceOn("c8")).toBe("/pieces/bK.svg");
  expect(pieceOn("h8")).toBe("/pieces/bR.svg");
  expect(pieceOn("f4")).toBe("/pieces/bQ.svg");
  expect(pieceOn("d5")).toBe("/pieces/bR.svg");
  expect(pieceOn("c5")).toBe("/pieces/wP.svg");
  expect(pieceOn("b4")).toBe("/pieces/wR.svg");
  expect(pieceOn("e2")).toBe("/pieces/wQ.svg");
  expect(pieceOn("g1")).toBe("/pieces/wK.svg");
  expect(pieceOn("e4")).toBeNull();
  expect(screen.getByRole("img").querySelectorAll("img")).toHaveLength(21);
});

test("black orientation puts h1 top left and a8 bottom right", () => {
  render(<LeakBoard fen={FEN} color="black" />);
  const all = squares();
  expect(all[0]?.getAttribute("data-square")).toBe("h1");
  expect(all[63]?.getAttribute("data-square")).toBe("a8");
});

test("white orientation puts a8 top left and h1 bottom right", () => {
  render(<LeakBoard fen={FEN} color="white" />);
  const all = squares();
  expect(all[0]?.getAttribute("data-square")).toBe("a8");
  expect(all[63]?.getAttribute("data-square")).toBe("h1");
});

test("squares alternate light and dark with a1 dark", () => {
  render(<LeakBoard fen={FEN} color="white" />);
  const shade = (square: string) =>
    screen.getByRole("img").querySelector(`[data-square="${square}"]`)?.getAttribute("data-shade");
  expect(shade("a1")).toBe("dark");
  expect(shade("h1")).toBe("light");
  expect(shade("a8")).toBe("light");
  expect(shade("e4")).toBe("light");
});

test("the label names the side to move and the caption, and piece images are decorative", () => {
  render(<LeakBoard fen={FEN} color="black" caption="Your biggest leak: pieces left hanging" />);
  expect(screen.getByRole("img").getAttribute("aria-label")).toBe(
    "Position, Black to move. Your biggest leak: pieces left hanging",
  );
  for (const img of screen.getByRole("img").querySelectorAll("img")) {
    expect(img.getAttribute("alt")).toBe("");
  }
});

test("without a caption the label names only the side to move", () => {
  render(<LeakBoard fen={FEN.replace(" b ", " w ")} color="white" />);
  expect(screen.getByRole("img").getAttribute("aria-label")).toBe("Position, White to move");
});
