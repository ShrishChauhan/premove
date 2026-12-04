/** A side of the board. */
export type Color = "white" | "black";

/**
 * An engine evaluation from White's point of view, as Lichess sends it.
 * `cp` is centipawns. `mate` is moves to mate, negative when Black mates.
 */
export type Eval = { kind: "cp"; cp: number } | { kind: "mate"; mate: number };

/**
 * One engine line: its first move and the eval from White's view.
 * `pv` is the principal variation in UCI, when the engine sent it. Its first move equals `uci`.
 */
export type Line = { uci: string; eval: Eval; pv?: string[] };

/** One player of a game. Anonymous and AI players have no `userId`. */
export type Player = {
  /** Lichess user id, lowercase. */
  userId?: string;
  /** Display name, in the case the user chose. */
  name?: string;
  rating?: number;
  /** Stockfish level when the player is the Lichess AI. */
  aiLevel?: number;
};

/** One ply of a game. */
export type Move = {
  /** 0-based. Ply 0 is White's first move. */
  ply: number;
  color: Color;
  san: string;
  /** From and to squares, plus the promotion piece. Castling is the king's move, for example `e1g1`. */
  uci: string;
  /** The position before this move. */
  fenBefore: string;
  /** The mover's clock after this move, in centiseconds. Undefined for games without clocks. */
  clockAfterCs?: number;
  /** The Lichess eval after this move. Undefined when the game has no analysis or Lichess sent none. */
  evalAfter?: Eval;
};

/** The site a game comes from. */
export type Provider = "lichess" | "chesscom";

/** A parsed standard chess game from the Lichess export or a Chess.com archive. */
export type Game = {
  /** Undefined for Lichess. The Chess.com parser sets `chesscom`. */
  provider?: Provider;
  id: string;
  rated: boolean;
  /** Lichess speed, for example `blitz` or `correspondence`. */
  speed: string;
  perf: string;
  /** Unix time in milliseconds. */
  createdAt: number;
  /** How the game ended, for example `mate`, `resign` or `outoftime`. */
  status: string;
  /** Undefined for a draw. */
  winner?: Color;
  players: { white: Player; black: Player };
  opening?: { eco: string; name: string; ply: number };
  /** First ply of the middlegame and the endgame, from Lichess. Either can be missing. */
  division: { middle?: number; end?: number };
  /** Undefined for correspondence and unlimited games. */
  clock?: { initialCs: number; incrementCs: number };
  moves: Move[];
};

/** Why a line of the export did not become a `Game`. */
export type SkipReason =
  "not-json" | "missing-fields" | "variant" | "from-position" | "illegal-move" | "no-moves";

/** A line of the export that the parser skipped. */
export type SkippedGame = { id?: string; reason: SkipReason };

/** The result of parsing one export. */
export type ParseResult = { games: Game[]; skipped: SkippedGame[] };
