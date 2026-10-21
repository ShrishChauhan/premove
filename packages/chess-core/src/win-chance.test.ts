import { describe, expect, it } from "vitest";

import type { Eval } from "./types";
import { moverDrop, winChance } from "./win-chance";

const cp = (value: number): Eval => ({ kind: "cp", cp: value });
const mate = (value: number): Eval => ({ kind: "mate", mate: value });

// Only the side-to-move field of a FEN matters here.
const WHITE_FEN = "8/8/8/8/8/8/8/8 w - - 0 1";
const BLACK_FEN = "8/8/8/8/8/8/8/8 b - - 0 1";

describe("winChance", () => {
  it("is 50 at 0 cp", () => {
    expect(winChance(cp(0), "white")).toBe(50);
  });

  it("is symmetric around 50", () => {
    expect(winChance(cp(300), "white")).toBeCloseTo(75.11, 1);
    expect(winChance(cp(-300), "white")).toBeCloseTo(24.89, 1);
  });

  it("clamps evals at 1,000 cp", () => {
    expect(winChance(cp(5000), "white")).toBe(winChance(cp(1000), "white"));
    expect(winChance(cp(-5000), "black")).toBe(winChance(cp(-1000), "black"));
  });

  it("gives 100 and 0 for mates", () => {
    expect(winChance(mate(3), "black")).toBe(100);
    expect(winChance(mate(-3), "white")).toBe(0);
  });

  it("resolves mate 0 with the side to move", () => {
    expect(winChance(mate(0), "white")).toBe(0);
    expect(winChance(mate(0), "black")).toBe(100);
  });
});

describe("moverDrop", () => {
  it("is positive when a White move loses win chance", () => {
    expect(moverDrop(WHITE_FEN, cp(0), cp(-300))).toBeCloseTo(25.11, 1);
  });

  it("is positive when a Black move loses win chance", () => {
    expect(moverDrop(BLACK_FEN, cp(0), cp(300))).toBeCloseTo(25.11, 1);
  });

  it("is negative when the move gains", () => {
    expect(moverDrop(WHITE_FEN, cp(0), cp(100))).toBeLessThan(0);
  });

  it("is 0 when White mates", () => {
    expect(moverDrop(WHITE_FEN, mate(1), mate(0))).toBe(0);
  });

  it("is 0 when Black mates", () => {
    expect(moverDrop(BLACK_FEN, mate(-1), mate(0))).toBe(0);
  });

  it("reaches the Lichess error levels at the expected evals", () => {
    const drop = (after: number) => moverDrop(WHITE_FEN, cp(0), cp(after));
    expect(drop(-80)).toBeGreaterThanOrEqual(5);
    expect(drop(-80)).toBeLessThan(10);
    expect(drop(-140)).toBeGreaterThanOrEqual(10);
    expect(drop(-140)).toBeLessThan(15);
    expect(drop(-250)).toBeGreaterThanOrEqual(15);
  });
});
