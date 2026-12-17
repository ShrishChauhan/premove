import { describe, expect, it } from "vitest";

import type { LeakMove } from "./report-leak";
import { leakCard, leakPosition, slideLeak } from "./report-leak";
import { fact } from "./test-fixtures";

// White to move, so the position color is white.
const FEN = "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1";

const move = (extra: Partial<LeakMove> = {}): LeakMove => ({
  ...fact(),
  fenBefore: FEN,
  uci: "e2e3",
  best: "e2e4",
  criticality: "normal",
  ...extra,
});

const hanging = (gameId: string, drop: number, extra: Partial<LeakMove> = {}) =>
  move({ gameId, drop, errorClass: "mistake", motifs: ["hangs-piece"], ...extra });

describe("leakCard", () => {
  it("sums the drops of a leak and counts its games and the positions", () => {
    const card = leakCard([hanging("a", 12), hanging("a", 16), hanging("b", 11), move()]);
    expect(card.candidates).toHaveLength(1);
    expect(card.leak).toMatchObject({
      id: "hangs-piece",
      cost: 39,
      moves: 3,
      games: 2,
      positions: 4,
    });
  });

  it("counts a missed mate as at least a mistake drop", () => {
    const mate = (gameId: string) =>
      move({ gameId, drop: 3, errorClass: "mistake", missedMate: true });
    const card = leakCard([mate("a"), mate("b"), mate("c")]);
    expect(card.leak).toMatchObject({ id: "missed-mate", cost: 30, moves: 3, games: 3 });
  });

  it("never counts a good move, even a rushed critical one", () => {
    const rushed = (gameId: string) => move({ gameId, timeUse: "rushed-critical", drop: 2 });
    expect(leakCard([rushed("a"), rushed("b"), rushed("c")]).leak).toBeUndefined();
  });

  it("needs 3 moves in at least 2 games", () => {
    expect(leakCard([hanging("a", 20), hanging("a", 20), hanging("a", 20)]).leak).toBeUndefined();
    expect(leakCard([hanging("a", 20), hanging("b", 20)]).leak).toBeUndefined();
  });

  it("sorts by cost, then moves, then the fixed leak order", () => {
    const capture = (gameId: string, drop: number) =>
      move({ gameId, drop, errorClass: "mistake", motifs: ["missed-capture"] });
    const lowClock = (gameId: string, drop: number) =>
      move({ gameId, drop, errorClass: "mistake", clockBucket: "under-30s" });
    const card = leakCard([
      hanging("a", 10),
      hanging("b", 10),
      hanging("c", 10),
      capture("a", 10),
      capture("b", 10),
      capture("c", 10),
      lowClock("a", 6),
      lowClock("b", 6),
      lowClock("c", 6),
      lowClock("d", 12),
    ]);
    expect(card.candidates.map((l) => [l.id, l.cost, l.moves])).toEqual([
      ["time-trouble", 30, 4],
      ["hangs-piece", 30, 3],
      ["missed-capture", 30, 3],
    ]);
  });

  it("counts one move in every leak it belongs to", () => {
    const both = (gameId: string) =>
      hanging(gameId, 15, { errorClass: "blunder", clockBucket: "under-30s" });
    const card = leakCard([both("a"), both("b"), both("c")]);
    expect(card.candidates.map((l) => l.id)).toEqual(["hangs-piece", "time-trouble"]);
  });

  it("gives the biggest leak a position", () => {
    const card = leakCard([hanging("a", 12), hanging("b", 16), hanging("c", 11)]);
    expect(card.leak?.position).toEqual({
      gameId: "b",
      ply: 20,
      fen: FEN,
      color: "white",
      solution: "e2e4",
      played: "e2e3",
      drop: 16,
      criticality: "normal",
    });
  });
});

describe("leakPosition", () => {
  it("prefers a critical position over a larger drop", () => {
    const picked = leakPosition([
      hanging("a", 30),
      hanging("b", 12, { criticality: "critical" }),
      hanging("c", 20, { criticality: "obvious" }),
    ]);
    expect(picked?.gameId).toBe("b");
  });

  it("skips forced positions and moves without a best move", () => {
    const picked = leakPosition([
      hanging("a", 30, { criticality: "forced" }),
      hanging("b", 25, { best: undefined, criticality: undefined }),
      hanging("c", 10),
    ]);
    expect(picked?.gameId).toBe("c");
  });

  it("breaks ties by input order: earlier game, then lower ply", () => {
    const picked = leakPosition([
      hanging("a", 12, { ply: 30 }),
      hanging("a", 12, { ply: 40 }),
      hanging("b", 12, { ply: 22 }),
    ]);
    expect([picked?.gameId, picked?.ply]).toEqual(["a", 30]);
  });

  it("gives no position when no move qualifies", () => {
    expect(leakPosition([hanging("a", 12, { best: undefined })])).toBeUndefined();
  });

  it("reads the color to move from the FEN", () => {
    const black = "4k3/4p3/8/8/8/8/8/4K3 b - - 0 1";
    expect(leakPosition([hanging("a", 12, { fenBefore: black })])?.color).toBe("black");
  });
});

// A clean slide: 60 to 47 over 4 quiet moves, still 47 two moves later (fixtures/slides.json).
const SLIDE_WINS = [60, 57, 54, 50, 47, 47, 47];
const SLIDE_DROPS = [3, 3, 4, 3, 0, 0, 0];

// One game side's own moves on even plies from `first`.
const side = (gameId: string, extra: Partial<LeakMove> = {}, first = 20, wins = SLIDE_WINS) =>
  wins.map((winBefore, i) =>
    move({ gameId, ply: first + 2 * i, winBefore, drop: SLIDE_DROPS[i] ?? 0, ...extra }),
  );

const flat = side("x", {}, 20, [50, 50, 50, 50, 50, 50, 50]);

describe("slideLeak", () => {
  it("counts games with a slide, the games in the sample and the phase", () => {
    const moves = [
      ...side("a"),
      ...side("b", { phase: "endgame" }),
      ...side("c"),
      ...flat.map((m) => ({ ...m, gameId: "d" })),
    ];
    expect(slideLeak(moves)).toEqual({
      games: 3,
      total: 4,
      phases: { opening: 0, middlegame: 2, endgame: 1 },
    });
  });

  it("counts a game once per phase, even with two slides", () => {
    const moves = [...side("a"), ...side("a", {}, 40), ...side("b")];
    expect(slideLeak(moves)?.phases).toEqual({ opening: 0, middlegame: 2, endgame: 0 });
  });

  it("needs slides in at least 2 games", () => {
    expect(slideLeak([...side("a"), ...side("a", {}, 40)])).toBeUndefined();
  });

  it("ends a run at a gap in the plies", () => {
    const gap = (gameId: string) =>
      side(gameId).map((m, i) => (i >= 3 ? { ...m, ply: m.ply + 2 } : m));
    expect(slideLeak([...gap("a"), ...gap("b")])).toBeUndefined();
  });

  it("ends a run at a move without a win chance", () => {
    const blank = (gameId: string) =>
      side(gameId).map((m, i) => (i === 2 ? { ...m, winBefore: undefined } : m));
    expect(slideLeak([...blank("a"), ...blank("b")])).toBeUndefined();
  });
});

describe("leakCard with slides", () => {
  const moves = [...side("a"), ...side("b")];

  it("leaves the slide leak out by default", () => {
    expect(leakCard(moves)).not.toHaveProperty("slide");
  });

  it("adds the slide leak when asked", () => {
    expect(leakCard(moves, { slides: true }).slide).toMatchObject({ games: 2, total: 2 });
  });
});
