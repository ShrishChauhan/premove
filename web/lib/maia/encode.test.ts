import { createHash } from "node:crypto";

import { describe, expect, it } from "vitest";

import {
  eloBin,
  encodePosition,
  MAIA_MOVES,
  mirrorFen,
  mirrorUci,
  moveOdds,
} from "@/lib/maia/encode";
import fixtures from "@/lib/maia/fixtures.json";

// SHA-256 of the 1,880 moves of maia2's vocab.json (H3 part 1 Kaggle output), joined by "\n".
const VOCAB_SHA256 = "35df6667cd1fed1747a4b52b3f76a4662e7241c827d01980e14a88cd60cd4e40";

describe("MAIA_MOVES", () => {
  it("matches maia2's move list", () => {
    expect(MAIA_MOVES).toHaveLength(1880);
    expect(MAIA_MOVES.slice(0, 3)).toEqual(["a1h8", "a1a8", "a1g7"]);
    expect(MAIA_MOVES.at(-1)).toBe("h7g8n");
    const sha = createHash("sha256").update(MAIA_MOVES.join("\n")).digest("hex");
    expect(sha).toBe(VOCAB_SHA256);
  });
});

describe("eloBin", () => {
  it("maps ratings to maia2's 11 bins", () => {
    expect([800, 1099, 1100, 1199, 1200, 1999, 2000, 2800].map(eloBin)).toEqual([
      0, 0, 1, 1, 2, 9, 10, 10,
    ]);
  });
});

describe("mirrorFen", () => {
  it("flips the board, colors, turn, castling and en passant square", () => {
    expect(mirrorFen("4k2r/8/8/3pP3/8/8/8/R3K3 w Qk d6 0 30")).toBe(
      "r3k3/8/8/8/3Pp3/8/8/4K2R b Kq d3 0 30",
    );
  });
});

describe("mirrorUci", () => {
  it("flips ranks and keeps the promotion piece", () => {
    expect(mirrorUci("e7e8q")).toBe("e2e1q");
    expect(mirrorUci("g1f3")).toBe("g8f6");
  });
});

describe("encodePosition", () => {
  it("matches the Python encoder on every fixture", () => {
    expect(fixtures.length).toBeGreaterThan(30);
    for (const row of fixtures) {
      const got = encodePosition(row.fen);
      const on = [...got.boards.keys()].filter((i) => got.boards[i] === 1);
      expect(on, row.fen).toEqual(row.on);
      expect(
        [...got.legal].sort((a, b) => a - b),
        row.fen,
      ).toEqual(row.legal);
      expect(got.black).toBe(row.fen.split(" ")[1] === "b");
    }
  });

  it("maps promotions into the promotion part of the list", () => {
    const got = encodePosition("8/P6k/8/8/8/8/8/K7 w - - 0 1");
    const promotions = got.legal.filter((i) => i >= 1792).map((i) => MAIA_MOVES[i]);
    expect(promotions.sort()).toEqual(["a7a8b", "a7a8n", "a7a8q", "a7a8r"]);
  });

  it("throws on a bad FEN", () => {
    expect(() => encodePosition("not a fen")).toThrow();
  });
});

describe("moveOdds", () => {
  it("puts the fixture's top move first, in the real frame", () => {
    for (const row of fixtures) {
      const { legal, black } = encodePosition(row.fen);
      const logits = new Float32Array(MAIA_MOVES.length).fill(-5);
      logits[row.top] = 3;
      const odds = moveOdds(logits, legal, black);
      const top = MAIA_MOVES[row.top] ?? "";
      expect(odds[0]?.uci).toBe(black ? mirrorUci(top) : top);
      expect(odds).toHaveLength(legal.length);
      expect(odds.reduce((sum, move) => sum + move.p, 0)).toBeCloseTo(1, 6);
    }
  });

  it("ignores logits of illegal moves", () => {
    const { legal, black } = encodePosition("k7/8/8/8/8/8/p6K/8 b - - 0 1");
    const logits = new Float32Array(MAIA_MOVES.length);
    logits[0] = 100;
    const odds = moveOdds(logits, legal, black);
    expect(odds.map((move) => move.uci)).toContain("a2a1q");
    // Index 0 (a1h8) is illegal here, so the legal moves stay equal.
    for (const move of odds) expect(move.p).toBeCloseTo(1 / legal.length, 6);
  });
});
