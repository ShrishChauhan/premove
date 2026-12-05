import { type ErrorClass, type Eval, moverDrop, winChance } from "@premove/chess-core";

import { isForcing } from "@/lib/session/hints";
import { sideToMove, toFen } from "@/lib/session/position";

/**
 * One analyzed move of the user. Mirrors `MoveRow` in `api/src/premove/sessions/types.py`.
 *
 * The planner reads only these fields. `guestMoves` builds them from the report.
 */
export type GuestMove = {
  /** The game id: a Lichess id or a Chess.com uuid. */
  gameId: string;
  /** When the game was played, in Unix milliseconds. */
  playedAt: number;
  /** The move's ply, 1-based, as `move_analysis.ply` stores it. */
  ply: number;
  /** The position before the move, without the move counters. The user is to move. */
  epd: string;
  moveUci: string;
  bestMoveUci: string;
  /** The best eval before the move, from White's view. */
  evalBefore: Eval;
  /** The eval after the played move, from White's view. */
  evalAfter: Eval;
  error: ErrorClass;
  /** Stored tags. The planner reads only `criticality:critical`. */
  tags: string[];
};

/** The own-game kinds. A guest has no puzzles and no solved items. */
export type GuestKind = "conversion" | "better_move" | "which_blunder" | "anything_here";

/** One item of a guest session. */
export type PlannedGuestItem = {
  /** `${gameId}:${ply}:${kind}`, plus `:close` for the close item. */
  id: string;
  role: "warm_up" | "core" | "close";
  kind: GuestKind;
  epd: string;
  /** The expected move. Own-game items have one. */
  solutionUci: string[];
  gameId: string;
  ply: number;
};

/** A mover's win chance of at least 70 is winning. */
const WINNING_MIN = 70;
/** A mover's win chance from 35 to 65 is a draw. */
const DRAW_MIN = 35;
const DRAW_MAX = 65;
/** A mover's win chance of at most 25 is lost. */
const LOST_MAX = 25;
const CRITICAL_TAG = "criticality:critical";

/** Core items per session length, the stretch slot included. From `compose.py`. */
const CORE_COUNT = { 10: 5, 5: 2 } as const;
/** Own-game core items per session length, before the own-game fill. From `compose.py`. */
const OWN_GAME_MAX = { 10: 3, 5: 1 } as const;

/**
 * Plans the first session in the browser, with the rules of `compose` in
 * `api/src/premove/sessions/compose.py` for a user with no puzzles, attempts or solved items.
 *
 * That leaves a warm-up from the newest game and own-game core items. The stretch slot
 * stays empty (it is a puzzle), and so does the close (it needs a solved item or a puzzle).
 * No random choice is left, so the plan matches the Python planner exactly.
 *
 * @param moves - The user's analyzed moves.
 * @param minutes - The session length.
 * @returns The items in play order. Empty when no move has anything to train.
 */
export function planGuest(moves: GuestMove[], minutes: 5 | 10): PlannedGuestItem[] {
  const used = new Set<string>();
  // `_Planner.claim`: one item per position.
  const claim = (item: PlannedGuestItem | undefined) => {
    if (!item || used.has(item.epd)) return undefined;
    used.add(item.epd);
    return item;
  };
  const warmUp = claim(lastGameMoment(moves));

  // Without puzzles the stretch slot stays empty, so 10 minutes has 4 regular items.
  const regularCount = CORE_COUNT[minutes] - (minutes === 10 ? 1 : 0);
  const sources = [
    conversionMisses(moves),
    betterMoves(moves),
    whichBlunders(moves),
    anythingHere(moves),
  ];
  // `_Planner.own_items`: up to `limit` items, one per source per round. Consumes the sources.
  const ownItems = (limit: number) => {
    const taken: PlannedGuestItem[] = [];
    while (taken.length < limit && sources.some((source) => source.length)) {
      for (const source of sources) {
        while (source.length && taken.length < limit) {
          const item = claim(source.shift());
          if (item) {
            taken.push(item);
            break;
          }
        }
      }
    }
    return taken;
  };
  const regular = ownItems(OWN_GAME_MAX[minutes]);
  // Puzzles would fill the rest. A guest has none, so own-game items fill.
  regular.push(...ownItems(regularCount - regular.length));

  const session = arrange(regular);
  return warmUp ? [{ ...warmUp, role: "warm_up" }, ...session] : session;
}

/**
 * Ends the guest session on the warm-up again, so the first session ends on a likely win.
 * The Python planner has no such rule: a signed-in user's close is a solved item or a puzzle.
 *
 * @param items - A plan from `planGuest`.
 * @returns The plan plus a close item that replays the warm-up. Without a warm-up, the plan as is.
 */
export function withGuestClose(items: PlannedGuestItem[]): PlannedGuestItem[] {
  const warmUp = items[0];
  if (warmUp?.role !== "warm_up") return items;
  return [...items, { ...warmUp, role: "close", id: `${warmUp.id}:close` }];
}

// `is_conversion_miss` in `candidates.py`: the move threw away a win or a draw.
function isConversionMiss(move: GuestMove): boolean {
  if (move.error === "good") return false;
  const mover = sideToMove(move.epd);
  let before = winChance(move.evalBefore, mover);
  let after = winChance(move.evalAfter, mover === "white" ? "black" : "white");
  if (mover === "black") [before, after] = [100 - before, 100 - after];
  const fromWin = before >= WINNING_MIN && after <= DRAW_MAX;
  const fromDraw = before >= DRAW_MIN && before <= DRAW_MAX && after <= LOST_MAX;
  return fromWin || fromDraw;
}

const forcing = (move: GuestMove, uci: string) => isForcing(toFen(move.epd), uci);

// `conversion_misses` in `candidates.py`.
function conversionMisses(moves: GuestMove[]): PlannedGuestItem[] {
  return sorted(moves)
    .filter(isConversionMiss)
    .map((m) => own(m, "conversion", m.bestMoveUci));
}

// `better_moves` in `candidates.py`: mistakes and blunders with a forcing best move.
function betterMoves(moves: GuestMove[]): PlannedGuestItem[] {
  return sorted(moves)
    .filter(
      (m) =>
        (m.error === "mistake" || m.error === "blunder") &&
        !isConversionMiss(m) &&
        forcing(m, m.bestMoveUci),
    )
    .map((m) => own(m, "better_move", m.bestMoveUci));
}

// `anything_here` in `candidates.py`: inaccuracies or worse with a quiet best move.
function anythingHere(moves: GuestMove[]): PlannedGuestItem[] {
  return sorted(moves)
    .filter((m) => m.error !== "good" && !isConversionMiss(m) && !forcing(m, m.bestMoveUci))
    .map((m) => own(m, "anything_here", m.bestMoveUci));
}

// `which_blunders` in `candidates.py`. The solution is the move the user played.
function whichBlunders(moves: GuestMove[]): PlannedGuestItem[] {
  return sorted(moves)
    .filter((m) => m.error === "blunder")
    .map((m) => own(m, "which_blunder", m.moveUci));
}

// `last_game_moment` in `candidates.py`: the warm-up from the newest game.
// The forcing error with the highest drop, else the worst error, else the first critical
// good move with the played move as the solution. Drop ties go to the lowest ply.
function lastGameMoment(moves: GuestMove[]): PlannedGuestItem | undefined {
  let newest: GuestMove | undefined;
  for (const move of moves) {
    if (!newest || compareNewest(move, newest) > 0) newest = move;
  }
  if (!newest) return undefined;
  const game = sorted(moves.filter((m) => m.gameId === newest.gameId));
  const errors = game.filter((m) => m.error !== "good");
  const forcingErrors = errors.filter((m) => forcing(m, m.bestMoveUci));
  for (const pool of [forcingErrors, errors]) {
    let worst: GuestMove | undefined;
    for (const move of pool) {
      if (!worst || worse(move, worst)) worst = move;
    }
    if (worst) return own(worst, kindOf(worst, worst.bestMoveUci), worst.bestMoveUci);
  }
  const critical = game.find((m) => m.tags.includes(CRITICAL_TAG));
  return critical && own(critical, kindOf(critical, critical.moveUci), critical.moveUci);
}

// Python's key (drop, -ply): a higher drop, then a lower ply. Plies differ within a game.
function worse(a: GuestMove, b: GuestMove): boolean {
  const dropA = drop(a);
  const dropB = drop(b);
  return dropA > dropB || (dropA === dropB && a.ply < b.ply);
}

// `_arrange` in `compose.py`: the first order with the fewest same-kind neighbours.
// Orders come in the order of Python's `itertools.permutations`, so ties pick the same order.
function arrange(regular: PlannedGuestItem[]): PlannedGuestItem[] {
  let best: PlannedGuestItem[] = [];
  let bestCost = -1;
  for (const order of permutations(regular)) {
    let cost = 0;
    for (let i = 1; i < order.length; i++) {
      if (order[i - 1]?.kind === order[i]?.kind) cost++;
    }
    if (bestCost < 0 || cost < bestCost) {
      best = order;
      bestCost = cost;
    }
    if (cost === 0) break;
  }
  return best;
}

// Every order of the items, in lexicographic order of their indexes. One empty order for none.
function* permutations<T>(items: T[]): Generator<T[]> {
  if (!items.length) {
    yield [];
    return;
  }
  for (let i = 0; i < items.length; i++) {
    const rest = [...items.slice(0, i), ...items.slice(i + 1)];
    for (const tail of permutations(rest)) yield [items[i] as T, ...tail];
  }
}

// Python compares (played_at, game_id). Plain string order on ids, as Python's on lowercase UUIDs.
function compareNewest(a: GuestMove, b: GuestMove): number {
  if (a.playedAt !== b.playedAt) return a.playedAt - b.playedAt;
  return compareText(a.gameId, b.gameId);
}

// `_sorted`: by (game id, ply), in code-unit order.
function sorted(moves: GuestMove[]): GuestMove[] {
  return [...moves].sort((a, b) => compareText(a.gameId, b.gameId) || a.ply - b.ply);
}

function compareText(a: string, b: string): number {
  return a < b ? -1 : a > b ? 1 : 0;
}

function drop(move: GuestMove): number {
  return moverDrop(move.epd, move.evalBefore, move.evalAfter);
}

// `_kind`: a forcing move asks for the better move, a quiet one asks "anything here?".
function kindOf(move: GuestMove, uci: string): GuestKind {
  return forcing(move, uci) ? "better_move" : "anything_here";
}

// `_own`: an own-game core item.
function own(move: GuestMove, kind: GuestKind, solution: string): PlannedGuestItem {
  return {
    id: `${move.gameId}:${move.ply}:${kind}`,
    role: "core",
    kind,
    epd: move.epd,
    solutionUci: [solution],
    gameId: move.gameId,
    ply: move.ply,
  };
}
