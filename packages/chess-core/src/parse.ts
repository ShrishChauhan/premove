import { Chess } from "chess.js";

import type { Color, Eval, Game, Move, ParseResult, Player, SkippedGame } from "./types";

// The fields of one Lichess export line that the parser reads.
type RawPlayer = { user?: { id: string; name: string }; rating?: number; aiLevel?: number };
type RawGame = {
  id?: string;
  rated?: boolean;
  variant?: string;
  speed?: string;
  perf?: string;
  createdAt?: number;
  status?: string;
  winner?: Color;
  initialFen?: string;
  players?: { white?: RawPlayer; black?: RawPlayer };
  opening?: { eco: string; name: string; ply: number };
  moves?: string;
  clocks?: number[];
  analysis?: { eval?: number; mate?: number }[];
  clock?: { initial: number; increment: number };
  division?: { middle?: number; end?: number };
};

/**
 * Parses a Lichess games export in ndjson format.
 *
 * @param ndjson - The response body: one JSON game per line.
 * @returns The games that parsed, and the lines that did not, with a reason.
 */
export function parseGames(ndjson: string): ParseResult {
  const result: ParseResult = { games: [], skipped: [] };
  for (const line of ndjson.split("\n")) {
    if (line.trim() === "") continue;
    let raw: unknown;
    try {
      raw = JSON.parse(line);
    } catch {
      result.skipped.push({ reason: "not-json" });
      continue;
    }
    const parsed = parseGame(raw);
    if ("moves" in parsed) result.games.push(parsed);
    else result.skipped.push(parsed);
  }
  return result;
}

/**
 * Parses one game of the Lichess export.
 *
 * @param raw - One export line, already parsed from JSON.
 * @returns The game, or a skip with its reason.
 */
export function parseGame(raw: unknown): Game | SkippedGame {
  const game = raw as RawGame;
  if (typeof game !== "object" || game === null || typeof game.id !== "string") {
    return { reason: "missing-fields" };
  }
  const id = game.id;
  // The report trains standard chess from the start position. Chess960 also has an initialFen,
  // so the variant check comes first.
  if (game.variant === "fromPosition") return { id, reason: "from-position" };
  if (game.variant !== "standard") return { id, reason: "variant" };
  if (game.initialFen !== undefined) return { id, reason: "from-position" };
  if (!game.moves) return { id, reason: "no-moves" };

  const moves = parseMoves(game);
  if (!moves) return { id, reason: "illegal-move" };

  return {
    id,
    rated: game.rated ?? false,
    speed: game.speed ?? "",
    perf: game.perf ?? "",
    createdAt: game.createdAt ?? 0,
    status: game.status ?? "",
    ...(game.winner ? { winner: game.winner } : {}),
    players: { white: player(game.players?.white), black: player(game.players?.black) },
    ...(game.opening ? { opening: game.opening } : {}),
    division: { ...game.division },
    ...(game.clock
      ? { clock: { initialCs: game.clock.initial * 100, incrementCs: game.clock.increment * 100 } }
      : {}),
    moves,
  };
}

// Returns undefined when a SAN is illegal. A half-parsed game would give wrong tags.
function parseMoves(game: RawGame): Move[] | undefined {
  const chess = new Chess();
  const moves: Move[] = [];
  for (const [ply, san] of game.moves!.split(" ").entries()) {
    const fenBefore = chess.fen();
    let played;
    try {
      played = chess.move(san);
    } catch {
      return undefined;
    }
    const move: Move = {
      ply,
      color: ply % 2 === 0 ? "white" : "black",
      san,
      uci: played.from + played.to + (played.promotion ?? ""),
      fenBefore,
    };
    // clocks[i] is the clock after ply i. Games that end without mate have one more entry,
    // the side to move's clock at the end. The PGN export test checks this mapping.
    const clock = game.clocks?.[ply];
    if (clock !== undefined) move.clockAfterCs = clock;
    // analysis[i] is the eval after ply i. Lichess sends no entry after a mating move.
    const evalAfter = toEval(game.analysis?.[ply]);
    if (evalAfter) move.evalAfter = evalAfter;
    moves.push(move);
  }
  return moves;
}

function toEval(entry: { eval?: number; mate?: number } | undefined): Eval | undefined {
  if (entry?.mate !== undefined) return { kind: "mate", mate: entry.mate };
  if (entry?.eval !== undefined) return { kind: "cp", cp: entry.eval };
  return undefined;
}

function player(raw: RawPlayer | undefined): Player {
  const result: Player = {};
  if (raw?.user) {
    result.userId = raw.user.id;
    result.name = raw.user.name;
  }
  if (raw?.rating !== undefined) result.rating = raw.rating;
  if (raw?.aiLevel !== undefined) result.aiLevel = raw.aiLevel;
  return result;
}
