import { Chess } from "chess.js";
import type { Color, Move as ChessMove, PieceSymbol, Square } from "chess.js";

/**
 * Piece relations from legal moves only: hanging pieces, pins, discovered attacks, forks,
 * skewers, batteries, sole defenders, overloaded pieces and blocks (G2a3).
 *
 * A port of `packages/chess-core-py/src/premove_chess/relations.py`. Both ports must pass
 * `fixtures/relations.json`. SEE (static exchange evaluation) plays out the captures on one
 * square. At each step the side to move recaptures with its cheapest legal capturer or stops,
 * whichever is better for it. A pinned piece has no legal capture, so it drops out.
 */

/** Piece values in pawns. The king outranks every piece, so a pin to it is always a pin. */
export const RELATION_VALUES: Record<PieceSymbol, number> = {
  p: 1,
  n: 3,
  b: 3,
  r: 5,
  q: 9,
  k: 1000,
};

/**
 *
 */
export interface Hanging {
  square: Square;
  piece: PieceSymbol;
  color: Color;
  gain: number;
}
/**
 *
 */
export interface Pin {
  pinner: Square;
  pinned: Square;
  behind: Square;
  color: Color;
}
/**
 *
 */
export interface Discovered {
  slider: Square;
  target: Square;
  color: Color;
}
/**
 *
 */
export interface Fork {
  square: Square;
  targets: Square[];
  color: Color;
}
/**
 *
 */
export interface Skewer {
  slider: Square;
  front: Square;
  behind: Square;
  color: Color;
}
/**
 *
 */
export interface Battery {
  first: Square;
  second: Square;
  color: Color;
}
/**
 *
 */
export interface SoleDefender {
  defender: Square;
  target: Square;
  color: Color;
}
/**
 *
 */
export interface Overloaded {
  square: Square;
  targets: Square[];
  color: Color;
}
/**
 *
 */
export interface Block {
  square: Square;
  slider: Square;
  target: Square;
  color: Color;
}

const TARGETS: PieceSymbol[] = ["n", "b", "r", "q"];
const SLIDERS: PieceSymbol[] = ["b", "r", "q"];
/** The python-chess piece order, so ties between promotions break the same way in both ports. */
const PROMOTION_ORDER: Partial<Record<PieceSymbol, number>> = { n: 2, b: 3, r: 4, q: 5 };
const KNIGHT_STEPS = [
  [1, 2],
  [2, 1],
  [2, -1],
  [1, -2],
  [-1, -2],
  [-2, -1],
  [-2, 1],
  [-1, 2],
];
const KING_STEPS = [
  [1, 0],
  [1, 1],
  [0, 1],
  [-1, 1],
  [-1, 0],
  [-1, -1],
  [0, -1],
  [1, -1],
];
const DIAGONALS = KING_STEPS.filter(([f, r]) => f !== 0 && r !== 0);
const LINES = KING_STEPS.filter(([f, r]) => f === 0 || r === 0);

const other = (color: Color): Color => (color === "w" ? "b" : "w");
const file = (s: Square) => s.charCodeAt(0) - 97;
const rank = (s: Square) => Number(s[1]) - 1;
/**
 * The python-chess square index: a1 is 0, h8 is 63. Every list sorts by it.
 * @param s - A square.
 */
const index = (s: Square) => file(s) + 8 * rank(s);
const at = (f: number, r: number): Square | undefined =>
  f >= 0 && f < 8 && r >= 0 && r < 8
    ? (`${String.fromCharCode(97 + f)}${r + 1}` as Square)
    : undefined;
const byIndex = (a: Square, b: Square) => index(a) - index(b);
const value = (chess: Chess, s: Square) => RELATION_VALUES[chess.get(s)?.type ?? "p"];

function squares(chess: Chess, color: Color): Square[] {
  const out: Square[] = [];
  for (const row of chess.board()) for (const p of row) if (p?.color === color) out.push(p.square);
  return out.sort(byIndex);
}

/**
 * The squares the piece on `s` attacks, as python-chess `Board.attacks`.
 * @param chess - A position.
 * @param s - A square.
 */
function attacks(chess: Chess, s: Square): Square[] {
  const piece = chess.get(s);
  if (!piece) return [];
  const out: Square[] = [];
  const step = (steps: number[][], slide: boolean) => {
    for (const [df, dr] of steps) {
      let f = file(s) + (df ?? 0);
      let r = rank(s) + (dr ?? 0);
      for (let t = at(f, r); t; t = at(f, r)) {
        out.push(t);
        if (!slide || chess.get(t)) break;
        f += df ?? 0;
        r += dr ?? 0;
      }
    }
  };
  const forward = piece.color === "w" ? 1 : -1;
  if (piece.type === "p")
    step(
      [
        [1, forward],
        [-1, forward],
      ],
      false,
    );
  if (piece.type === "n") step(KNIGHT_STEPS, false);
  if (piece.type === "k") step(KING_STEPS, false);
  if (piece.type === "b" || piece.type === "q") step(DIAGONALS, true);
  if (piece.type === "r" || piece.type === "q") step(LINES, true);
  return out.sort(byIndex);
}

const attackers = (chess: Chess, color: Color, s: Square) =>
  squares(chess, color).filter((a) => attacks(chess, a).includes(s));

/**
 * The unit step from `a` to `b`, or undefined when they share no line.
 * @param a - The first square.
 * @param b - The second square.
 */
function direction(a: Square, b: Square): [number, number] | undefined {
  const df = file(b) - file(a);
  const dr = rank(b) - rank(a);
  if (df === 0 && dr === 0) return undefined;
  if (df !== 0 && dr !== 0 && Math.abs(df) !== Math.abs(dr)) return undefined;
  return [Math.sign(df), Math.sign(dr)];
}

/**
 * The squares strictly between `a` and `b` on one line, as python-chess `between`.
 * @param a - The first square.
 * @param b - The second square.
 */
function between(a: Square, b: Square): Square[] {
  const d = direction(a, b);
  if (!d) return [];
  const out: Square[] = [];
  for (
    let t = at(file(a) + d[0], rank(a) + d[1]);
    t && t !== b;
    t = at(file(t) + d[0], rank(t) + d[1])
  )
    out.push(t);
  return out;
}

/**
 * A piece of this kind moves along the line from `a` to `b`.
 * @param kind - The piece type, or undefined for an empty square.
 * @param a - The first square.
 * @param b - The second square.
 */
function rides(kind: PieceSymbol | undefined, a: Square, b: Square): boolean {
  const straight = file(a) === file(b) || rank(a) === rank(b);
  return kind === "q" || kind === (straight ? "r" : "b");
}

function captures(chess: Chess, s: Square): ChessMove[] {
  return chess.moves({ verbose: true }).filter((m) => m.to === s && m.captured !== undefined);
}

function gainOf(m: ChessMove): number {
  let gain = RELATION_VALUES[m.captured ?? "p"];
  if (m.promotion) gain += RELATION_VALUES[m.promotion] - RELATION_VALUES.p;
  return gain;
}

function play(chess: Chess, m: { from: string; to: string; promotion?: string }): Chess {
  const next = new Chess(chess.fen());
  next.move(m);
  return next;
}

function seeOn(chess: Chess, s: Square): number {
  const moves = captures(chess, s);
  if (moves.length === 0) return 0;
  const key = (m: ChessMove) =>
    RELATION_VALUES[m.piece] * 10 + (m.promotion ? (PROMOTION_ORDER[m.promotion] ?? 0) : 0);
  const move = moves.reduce((best, m) => (key(m) < key(best) ? m : best));
  return Math.max(0, gainOf(move) - seeOn(play(chess, move), s));
}

function winOn(chess: Chess, s: Square): number {
  let best = 0;
  for (const m of captures(chess, s)) best = Math.max(best, gainOf(m) - seeOn(play(chess, m), s));
  return best;
}

/**
 * What the side to move gains on `square` when both sides take or stop at will.
 * @param fen - Any position.
 * @param square - The square of the exchange.
 */
export const see = (fen: string, square: Square) => seeOn(new Chess(fen), square);

/**
 * The best gain for the side to move from any first capture on `square`, then SEE.
 * @param fen - Any position.
 * @param square - The square of the exchange.
 */
export const win = (fen: string, square: Square) => winOn(new Chess(fen), square);

function hangingOn(chess: Chess): Hanging[] {
  const color = other(chess.turn());
  const out: Hanging[] = [];
  for (const s of squares(chess, color)) {
    const piece = chess.get(s)?.type;
    if (!piece || !TARGETS.includes(piece)) continue;
    const gain = winOn(chess, s);
    if (gain > 0) out.push({ square: s, piece, color, gain });
  }
  return out;
}

/**
 * Knights, bishops, rooks and queens of the side not to move that the side to move wins.
 * @param fen - Any position.
 */
export const hanging = (fen: string) => hangingOn(new Chess(fen));

/**
 * The same position with the other side to move and no en passant square.
 * @param chess - A position.
 */
function passed(chess: Chess): Chess {
  const parts = chess.fen().split(" ");
  parts[1] = other(chess.turn());
  parts[3] = "-";
  return new Chess(parts.join(" "), { skipValidation: true });
}

function threatenedOn(chess: Chess, color: Color): Hanging[] {
  if (chess.turn() !== color) return hangingOn(chess);
  if (!chess.inCheck()) return hangingOn(passed(chess));
  let common: Map<Square, Hanging> | undefined;
  for (const reply of chess.moves({ verbose: true })) {
    const found = new Map(hangingOn(play(chess, reply)).map((h) => [h.square, h]));
    const next = new Map<Square, Hanging>();
    for (const [s, h] of common ?? found) {
      const f = found.get(s);
      if (f) next.set(s, f.gain < h.gain ? f : h);
    }
    common = next;
    if (common.size === 0) return [];
  }
  return [...(common ?? new Map<Square, Hanging>()).values()].sort((a, b) =>
    byIndex(a.square, b.square),
  );
}

/**
 * The side to move can take the enemy piece on `s` and lose no material after SEE.
 * @param chess - A position.
 * @param s - The square of the enemy piece.
 * @param by - Only captures by the piece on this square count, when given.
 */
function takenOn(chess: Chess, s: Square, by?: Square): boolean {
  if (chess.get(s)?.color !== other(chess.turn())) return false;
  return captures(chess, s).some(
    (m) => (by === undefined || m.from === by) && gainOf(m) - seeOn(play(chess, m), s) >= 0,
  );
}

/**
 * Pieces of `color` the other side would win if it moved next. When `color` is to move and in
 * check, a piece counts when the other side still wins it after every legal reply, with the
 * smallest gain. Empty after checkmate.
 * @param fen - Any position.
 * @param color - The side whose pieces are checked.
 */
export const threatened = (fen: string, color: Color) => threatenedOn(new Chess(fen), color);

/**
 * The pin holds something: the behind piece is the king, the escape loses material, or the
 * pinned piece is attacked more times than it is defended (G6d). The escape test takes the
 * pinned piece off, gives the pinner's side the move and lets the pinner take the piece
 * behind. It counts when that capture gains after SEE.
 * @param chess - A position.
 * @param pin - A pin on it.
 */
function holds(chess: Chess, pin: Pin): boolean {
  if (chess.get(pin.behind)?.type === "k") return true;
  const escaped = new Chess(chess.fen(), { skipValidation: true });
  escaped.remove(pin.pinned);
  const parts = escaped.fen().split(" ");
  parts[1] = other(pin.color);
  parts[3] = "-";
  const turned = new Chess(parts.join(" "), { skipValidation: true });
  const take = turned
    .moves({ verbose: true })
    .find((m) => m.from === pin.pinner && m.to === pin.behind);
  if (take && value(chess, pin.behind) - seeOn(play(turned, take), pin.behind) > 0) return true;
  const attacked = attackers(chess, other(pin.color), pin.pinned).length;
  return attacked > attackers(chess, pin.color, pin.pinned).length;
}

/**
 * Every pin of both sides: a slider, one enemy piece, then a more valuable enemy piece.
 * A pawn counts as pinned only to its king. The pin must hold something (G6d). A pin is dropped
 * when the pinned side is to move and the pinned piece takes the pinner for free or for an even
 * trade (G6e).
 * @param fen - Any position.
 */
export function pins(fen: string): Pin[] {
  const chess = new Chess(fen);
  const out: Pin[] = [];
  for (const color of ["w", "b"] as Color[]) {
    const own = squares(chess, color);
    for (const pinner of squares(chess, other(color))) {
      const kind = chess.get(pinner)?.type;
      if (!kind || !SLIDERS.includes(kind)) continue;
      for (const behind of own) {
        const line = between(pinner, behind);
        if (line.length === 0 || !rides(kind, pinner, behind)) continue;
        const blockers = line.filter((t) => chess.get(t));
        const pinned = blockers[0];
        if (blockers.length !== 1 || !pinned || chess.get(pinned)?.color !== color) continue;
        if (chess.get(pinned)?.type === "p" && chess.get(behind)?.type !== "k") continue;
        const pin = { pinner, pinned, behind, color };
        if (value(chess, behind) <= value(chess, pinned) || !holds(chess, pin)) continue;
        if (!(chess.turn() === color && takenOn(chess, pinner, pinned))) out.push(pin);
      }
    }
  }
  return out.sort(
    (a, b) =>
      byIndex(a.pinned, b.pinned) || byIndex(a.pinner, b.pinner) || byIndex(a.behind, b.behind),
  );
}

/**
 * Lines the move opens from the mover's other sliders to the enemy king, a piece worth more
 * than the slider, or a piece the mover would win if it moved again.
 * @param fen - Any position.
 * @param uci - A legal move in UCI notation.
 */
export function discovered(fen: string, uci: string): Discovered[] {
  const chess = new Chess(fen);
  const mover = chess.turn();
  const from = uci.slice(0, 2) as Square;
  const to = uci.slice(2, 4) as Square;
  const after = play(chess, { from, to, promotion: uci[4] });
  const loose = new Set(threatenedOn(after, other(mover)).map((h) => h.square));
  const out: Discovered[] = [];
  for (const slider of squares(after, mover)) {
    const kind = after.get(slider)?.type;
    if (slider === to || !kind || !SLIDERS.includes(kind)) continue;
    for (const target of attacks(after, slider)) {
      if (after.get(target)?.color !== other(mover)) continue;
      if (!between(slider, target).includes(from)) continue;
      const worth = value(after, target) > value(after, slider);
      if (after.get(target)?.type === "k" || worth || loose.has(target))
        out.push({ slider, target, color: mover });
    }
  }
  return out.sort((a, b) => byIndex(a.slider, b.slider) || byIndex(a.target, b.target));
}

/**
 * Pieces that attack two or more enemy pieces that are the king, worth more, or loose. A fork
 * is dropped when the forked side is to move and takes the forker for free or for an even trade.
 * @param fen - Any position.
 */
export function forks(fen: string): Fork[] {
  const chess = new Chess(fen);
  const out: Fork[] = [];
  for (const color of ["w", "b"] as Color[]) {
    const loose = new Set(threatenedOn(chess, other(color)).map((h) => h.square));
    for (const square of squares(chess, color)) {
      const worth = value(chess, square);
      const targets = attacks(chess, square).filter(
        (t) =>
          chess.get(t)?.color === other(color) &&
          (chess.get(t)?.type === "k" || value(chess, t) > worth || loose.has(t)),
      );
      if (targets.length < 2 || (chess.turn() !== color && takenOn(chess, square))) continue;
      out.push({ square, targets, color });
    }
  }
  return out.sort((a, b) => byIndex(a.square, b.square));
}

/**
 * A slider attacks the king or a piece worth more, and a cheaper or equal piece stands behind.
 * The piece behind is a knight, bishop, rook or queen the slider wins once the front piece
 * moves: no other defender, or worth more than the slider. No skewer counts on a mating board,
 * or when the skewered side is to move and takes the slider for free or for an even trade.
 * @param fen - Any position.
 */
export function skewers(fen: string): Skewer[] {
  const chess = new Chess(fen);
  const out: Skewer[] = [];
  if (chess.isCheckmate()) return out;
  for (const color of ["w", "b"] as Color[]) {
    const own = squares(chess, color);
    for (const slider of squares(chess, other(color))) {
      const kind = chess.get(slider)?.type;
      if (!kind || !SLIDERS.includes(kind)) continue;
      if (chess.turn() === color && takenOn(chess, slider)) continue;
      for (const front of own) {
        if (!attacks(chess, slider).includes(front)) continue;
        if (value(chess, front) <= value(chess, slider)) continue;
        for (const behind of own) {
          const line = between(slider, behind);
          if (!line.includes(front) || !rides(kind, slider, behind)) continue;
          const back = chess.get(behind)?.type;
          if (!back || !TARGETS.includes(back)) continue;
          const guards = attackers(chess, color, behind).filter((g) => g !== front);
          if (guards.length > 0 && value(chess, behind) <= value(chess, slider)) continue;
          const blockers = line.filter((t) => chess.get(t));
          if (blockers.length === 1 && value(chess, behind) <= value(chess, front))
            out.push({ slider, front, behind, color });
        }
      }
    }
  }
  return out.sort((a, b) => byIndex(a.slider, b.slider) || byIndex(a.front, b.front));
}

/**
 * Pairs of sliders of one side on one line, nothing between, both riding that line.
 * @param fen - Any position.
 */
export function batteries(fen: string): Battery[] {
  const chess = new Chess(fen);
  const out: Battery[] = [];
  for (const color of ["w", "b"] as Color[]) {
    const sliders = squares(chess, color).filter((s) =>
      SLIDERS.includes(chess.get(s)?.type ?? "p"),
    );
    sliders.forEach((a, i) => {
      for (const b of sliders.slice(i + 1)) {
        if (!attacks(chess, a).includes(b)) continue;
        if (rides(chess.get(a)?.type, a, b) && rides(chess.get(b)?.type, b, a))
          out.push({ first: a, second: b, color });
      }
    });
  }
  return out.sort((x, y) => byIndex(x.first, y.first) || byIndex(x.second, y.second));
}

/**
 * The squares of the line through the king and an absolutely pinned piece, or undefined.
 * @param chess - A position.
 * @param color - The side whose pieces are checked.
 * @param piece - A piece of `color`.
 */
function pinLine(chess: Chess, color: Color, piece: Square): Square[] | undefined {
  const king = squares(chess, color).find((s) => chess.get(s)?.type === "k");
  if (!king) return undefined;
  const d = direction(king, piece);
  if (!d || between(king, piece).some((t) => chess.get(t))) return undefined;
  let t = at(file(piece) + d[0], rank(piece) + d[1]);
  while (t && !chess.get(t)) t = at(file(t) + d[0], rank(t) + d[1]);
  const p = t ? chess.get(t) : undefined;
  if (!t || !p || p.color === color || !SLIDERS.includes(p.type) || !rides(p.type, t, king))
    return undefined;
  const line: Square[] = [];
  for (const [df, dr] of [d, [-d[0], -d[1]]]) {
    for (
      let s = at(file(king) + (df ?? 0), rank(king) + (dr ?? 0));
      s;
      s = at(file(s) + (df ?? 0), rank(s) + (dr ?? 0))
    )
      line.push(s);
  }
  return [king, ...line];
}

function legalDefenders(chess: Chess, target: Square): Square[] {
  const color = chess.get(target)?.color;
  if (!color) return [];
  return attackers(chess, color, target).filter((d) => {
    const line = pinLine(chess, color, d);
    return !line || line.includes(target);
  });
}

function soleDefendersOn(chess: Chess): SoleDefender[] {
  const out: SoleDefender[] = [];
  for (const color of ["w", "b"] as Color[]) {
    for (const target of squares(chess, color)) {
      if (!TARGETS.includes(chess.get(target)?.type ?? "p")) continue;
      if (attackers(chess, other(color), target).length === 0) continue;
      const defenders = legalDefenders(chess, target);
      const [defender] = defenders;
      if (defenders.length === 1 && defender) out.push({ defender, target, color });
    }
  }
  return out.sort((a, b) => byIndex(a.defender, b.defender) || byIndex(a.target, b.target));
}

/**
 * Attacked knights, bishops, rooks and queens with exactly one legal defender.
 * @param fen - Any position.
 */
export const soleDefenders = (fen: string) => soleDefendersOn(new Chess(fen));

/**
 * Pieces that are the sole defender of two or more attacked pieces.
 * @param fen - Any position.
 */
export function overloaded(fen: string): Overloaded[] {
  const chess = new Chess(fen);
  const by = new Map<Square, Square[]>();
  for (const d of soleDefendersOn(chess))
    by.set(d.defender, [...(by.get(d.defender) ?? []), d.target]);
  return [...by.entries()]
    .filter(([, targets]) => targets.length >= 2)
    .map(([square, targets]) => ({
      square,
      targets: targets.sort(byIndex),
      color: chess.get(square)?.color ?? "w",
    }))
    .sort((a, b) => byIndex(a.square, b.square));
}

/**
 * Lines from enemy sliders to the mover's pieces that the moved piece now closes.
 * @param fen - Any position.
 * @param uci - A legal move in UCI notation.
 */
export function blocks(fen: string, uci: string): Block[] {
  const chess = new Chess(fen);
  const mover = chess.turn();
  const from = uci.slice(0, 2) as Square;
  const to = uci.slice(2, 4) as Square;
  const out: Block[] = [];
  for (const slider of squares(chess, other(mover))) {
    const kind = chess.get(slider)?.type;
    if (!kind || !SLIDERS.includes(kind) || slider === to) continue;
    for (const target of attacks(chess, slider)) {
      if (chess.get(target)?.color !== mover || target === from) continue;
      if (between(slider, target).includes(to))
        out.push({ square: to, slider, target, color: mover });
    }
  }
  return out.sort((a, b) => byIndex(a.slider, b.slider) || byIndex(a.target, b.target));
}
