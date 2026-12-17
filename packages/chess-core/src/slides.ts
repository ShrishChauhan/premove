import { MISTAKE_DROP } from "./move-tags";

/*
 * Slow slides (c8): a quiet run of own moves that loses win chance with no mistake. A port of
 * `premove_chess.slides.find_slides`. The Python detector diff stays in Python: the name gate
 * failed (plans/research-c8-slow-slides.md).
 *
 * A slide is a run of 3 to 8 own moves where:
 * 1. No move drops `MISTAKE_DROP` points or more.
 * 2. The mover's win chance before the first move lies between 20 and 80.
 * 3. The net loss is 10 points or more: win chance before the first move minus win chance
 *    before the own move after the run (the end point).
 * 4. Material balance is the same at the start and at the end point.
 * 5. The loss holds: two own moves after the end point, the mover is still 8 or more points
 *    below the start. A game side without those moves has no slide there.
 * Overlapping runs merge. Each group keeps its biggest-net window, the shorter one on a tie.
 */

const MIN_MOVES = 3;
const MAX_MOVES = 8;
const START_LOW = 20;
const START_HIGH = 80;
const NET_LOSS = 10;
const HOLD_LOSS = 8;
const HOLD_MOVES = 2;
const VALUES: Record<string, number> = { p: 1, n: 3, b: 3, r: 5, q: 9 };

/** One own move of a game side. */
export type OwnMove = {
  ply: number;
  /** The position before the move. */
  fen: string;
  /** The mover's win chance before the move, from 0 to 100. */
  win: number;
  /** The mover's drop in win chance on this move. */
  drop: number;
};

/** A slow slide. Plies are the first and last own move in the run. */
export type Slide = {
  firstPly: number;
  lastPly: number;
  startWin: number;
  /** The mover's win chance before the own move after the run. */
  endWin: number;
  net: number;
  worstPly: number;
  worstDrop: number;
  startFen: string;
  /** The position before the own move after the run. */
  endFen: string;
};

/**
 * Counts material from a FEN.
 *
 * @param fen - Any position.
 * @returns White's material minus Black's, in pawns (P 1, N 3, B 3, R 5, Q 9).
 */
export function material(fen: string): number {
  let sum = 0;
  for (const ch of fen.split(" ")[0] ?? "") {
    const value = VALUES[ch.toLowerCase()];
    if (value) sum += ch === ch.toUpperCase() ? value : -value;
  }
  return sum;
}

// Every [first, end point] index pair that meets rules 1 to 5, sorted by first index.
function windows(moves: OwnMove[]): [number, number][] {
  const out: [number, number][] = [];
  moves.forEach((first, i) => {
    if (first.win < START_LOW || first.win > START_HIGH) return;
    const last = Math.min(i + MAX_MOVES, moves.length - 1 - HOLD_MOVES);
    for (let end = i + MIN_MOVES; end <= last; end++) {
      if (moves.slice(i, end).some((m) => m.drop >= MISTAKE_DROP)) break;
      if (first.win - moves[end]!.win < NET_LOSS) continue;
      if (first.win - moves[end + HOLD_MOVES]!.win < HOLD_LOSS) continue;
      if (material(first.fen) !== material(moves[end]!.fen)) continue;
      out.push([i, end]);
    }
  });
  return out;
}

/**
 * Finds slow slides in one game side's own moves.
 *
 * @param moves - The side's own moves in ply order, with no gaps.
 * @returns The slides in order. Overlapping runs merge into one slide.
 */
export function findSlides(moves: OwnMove[]): Slide[] {
  const groups: [number, number][][] = [];
  for (const w of windows(moves)) {
    // Windows come sorted by first index, so an overlap can only touch the last group.
    const group = groups[groups.length - 1];
    if (group && w[0] < Math.max(...group.map(([, end]) => end))) group.push(w);
    else groups.push([w]);
  }
  const net = ([i, end]: [number, number]) => moves[i]!.win - moves[end]!.win;
  return groups.map((group) => {
    // Biggest net first, then the shorter window. The earlier window keeps a full tie.
    let [i, end] = group[0]!;
    for (const w of group) {
      if (net(w) > net([i, end]) || (net(w) === net([i, end]) && w[1] - w[0] < end - i)) {
        [i, end] = w;
      }
    }
    const run = moves.slice(i, end);
    // The first of equal drops wins, like Python `max`.
    const worst = run.reduce((a, b) => (b.drop > a.drop ? b : a));
    return {
      firstPly: moves[i]!.ply,
      lastPly: moves[end - 1]!.ply,
      startWin: moves[i]!.win,
      endWin: moves[end]!.win,
      net: net([i, end]),
      worstPly: worst.ply,
      worstDrop: worst.drop,
      startFen: moves[i]!.fen,
      endFen: moves[end]!.fen,
    };
  });
}
