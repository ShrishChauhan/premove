import { MISTAKE_DROP } from "./move-tags";
import type { Criticality, Phase } from "./move-tags";
import type { MoveFacts } from "./report-facts";
import { findSlides } from "./slides";
import type { Color } from "./types";

/** A leak needs at least this many error moves. */
export const MIN_LEAK_MOVES = 3;
/** A leak needs error moves in at least this many games. One bad game is not a habit. */
export const MIN_LEAK_GAMES = 2;

/** A habit that a tag counts on error moves. */
export type LeakId =
  "hangs-piece" | "missed-capture" | "rushed-critical" | "time-trouble" | "missed-mate";

/** The leaks in a fixed order. Ties between leaks go to the earlier one. */
export const LEAK_IDS: LeakId[] = [
  "hangs-piece",
  "missed-capture",
  "rushed-critical",
  "time-trouble",
  "missed-mate",
];

/** The facts of one move plus what a position to solve needs. */
export type LeakMove = MoveFacts & {
  fenBefore: string;
  /** The move the user played, in UCI notation. */
  uci: string;
  /** The engine's best move. Undefined for Lichess-eval moves. */
  best?: string;
  /** The mover's win chance before the move, from 0 to 100. Slow slides read it. */
  winBefore?: number;
};

/** A real position from the user's games to solve on the leak card. */
export type LeakPosition = {
  gameId: string;
  ply: number;
  fen: string;
  /** The side to move: the user. */
  color: Color;
  /** The engine's best move, in UCI notation. */
  solution: string;
  /** The move the user played, in UCI notation. */
  played: string;
  drop: number;
  criticality: Criticality;
};

/** One leak with its cost and sample. */
export type Leak = {
  id: LeakId;
  /** Win-chance points lost on the leak's moves. A missed mate counts at least `MISTAKE_DROP`. */
  cost: number;
  /** Error moves in the leak. */
  moves: number;
  /** Games with at least one of those moves. */
  games: number;
  /** All analyzed positions, the total the leak rests on. */
  positions: number;
  position?: LeakPosition;
};

/**
 * Card 4. Leaks can share moves: a blunder under 30 s that hangs a piece counts in two leaks.
 * So never add leak costs together.
 */
export type LeakCard = {
  /** The leak that costs the most points, with a position to solve. Undefined when none qualifies. */
  leak?: Leak;
  /** Every leak with at least `MIN_LEAK_MOVES` moves in `MIN_LEAK_GAMES` games, most costly first. */
  candidates: Leak[];
  /** Games with a slow slide. Only with the `slides` option, and in `MIN_LEAK_GAMES` games. */
  slide?: SlideLeak;
};

/**
 * Slow slides (c8): quiet runs of own moves that lose win chance with no single mistake. It
 * counts games, not moves, and names no concept.
 */
export type SlideLeak = {
  /** Games with at least one slide. */
  games: number;
  /** Games with analyzed moves, the total the leak rests on. */
  total: number;
  /** Games with a slide that starts in each phase. A game can count in two phases. */
  phases: Record<Phase, number>;
};

const IN_LEAK: Record<LeakId, (m: MoveFacts) => boolean> = {
  "hangs-piece": (m) => m.motifs.includes("hangs-piece"),
  "missed-capture": (m) => m.motifs.includes("missed-capture"),
  "rushed-critical": (m) => m.errorClass !== "good" && m.timeUse === "rushed-critical",
  "time-trouble": (m) => m.errorClass !== "good" && m.clockBucket === "under-30s",
  "missed-mate": (m) => m.missedMate,
};

// Win chance treats a won position as nearly 100, so a lost mate can show a tiny drop.
const cost = (m: MoveFacts) => (m.missedMate ? Math.max(m.drop, MISTAKE_DROP) : m.drop);

/**
 * Builds card 4: counts every leak and picks the most costly one.
 *
 * @param moves - The user's moves in report order: games in input order, then plies.
 * @param options - The options.
 * @param options.slides - Adds the slow slide leak. Off by default.
 * @returns The leak card. The biggest leak carries a position to solve when one qualifies.
 */
export function leakCard(moves: LeakMove[], options: { slides?: boolean } = {}): LeakCard {
  const card = moveLeaks(moves);
  if (!options.slides) return card;
  const slide = slideLeak(moves);
  return slide ? { ...card, slide } : card;
}

function moveLeaks(moves: LeakMove[]): LeakCard {
  const candidates: Leak[] = [];
  for (const id of LEAK_IDS) {
    const leakMoves = moves.filter(IN_LEAK[id]);
    const games = new Set(leakMoves.map((m) => m.gameId)).size;
    if (leakMoves.length < MIN_LEAK_MOVES || games < MIN_LEAK_GAMES) continue;
    candidates.push({
      id,
      cost: leakMoves.reduce((sum, m) => sum + cost(m), 0),
      moves: leakMoves.length,
      games,
      positions: moves.length,
    });
  }
  // Array sort is stable, so equal leaks keep the LEAK_IDS order.
  candidates.sort((a, b) => b.cost - a.cost || b.moves - a.moves);
  const top = candidates[0];
  if (!top) return { candidates };
  const leak = { ...top, position: leakPosition(moves.filter(IN_LEAK[top.id])) };
  return { leak, candidates: [leak, ...candidates.slice(1)] };
}

/**
 * Counts the games with a slow slide, by the phase of the slide's first move.
 *
 * @param moves - The user's moves in report order. A gap in a game's plies, or a move without
 *   `winBefore`, ends a run: no slide spans it.
 * @returns The slide leak. Undefined when fewer than `MIN_LEAK_GAMES` games have a slide.
 */
export function slideLeak(moves: LeakMove[]): SlideLeak | undefined {
  const phases: Record<Phase, Set<string>> = {
    opening: new Set(),
    middlegame: new Set(),
    endgame: new Set(),
  };
  for (const run of runs(moves)) {
    for (const slide of findSlides(
      run.map((m) => ({ ...m, fen: m.fenBefore, win: m.winBefore! })),
    )) {
      const first = run.find((m) => m.ply === slide.firstPly)!;
      phases[first.phase].add(first.gameId);
    }
  }
  const games = new Set([...phases.opening, ...phases.middlegame, ...phases.endgame]).size;
  if (games < MIN_LEAK_GAMES) return undefined;
  return {
    games,
    total: new Set(moves.map((m) => m.gameId)).size,
    phases: {
      opening: phases.opening.size,
      middlegame: phases.middlegame.size,
      endgame: phases.endgame.size,
    },
  };
}

// Splits moves into runs of one game's consecutive own moves that all have a win chance.
function runs(moves: LeakMove[]): LeakMove[][] {
  const out: LeakMove[][] = [];
  let run: LeakMove[] = [];
  for (const m of moves) {
    const last = run[run.length - 1];
    const next = last && last.gameId === m.gameId && m.ply === last.ply + 2;
    if (last && (!next || m.winBefore === undefined)) {
      out.push(run);
      run = [];
    }
    if (m.winBefore !== undefined) run.push(m);
  }
  out.push(run);
  return out;
}

/**
 * Picks the position to solve from a leak's moves.
 *
 * @param moves - The leak's moves in report order.
 * @returns A critical position first, then the largest drop, then the earliest move. Moves
 *   without a best move or in a forced position are skipped. Undefined when none is left.
 */
export function leakPosition(moves: LeakMove[]): LeakPosition | undefined {
  const critical = (m: LeakMove) => m.criticality === "critical";
  // A critical position has one good move, so the puzzle has one clear answer.
  const better = (m: LeakMove, p: LeakMove) =>
    critical(m) !== critical(p) ? critical(m) : m.drop > p.drop;
  let picked: LeakMove | undefined;
  for (const m of moves) {
    if (!m.best || !m.criticality || m.criticality === "forced") continue;
    if (!picked || better(m, picked)) picked = m;
  }
  if (!picked) return undefined;
  return {
    gameId: picked.gameId,
    ply: picked.ply,
    fen: picked.fenBefore,
    color: picked.fenBefore.split(" ")[1] === "b" ? "black" : "white",
    solution: picked.best!,
    played: picked.uci,
    drop: picked.drop,
    criticality: picked.criticality!,
  };
}
