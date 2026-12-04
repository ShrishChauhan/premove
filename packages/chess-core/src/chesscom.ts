import { Chess } from "chess.js";

import type { Color, Game, Move, Player, SkippedGame } from "./types";

// The fields of one Chess.com archive game that the parser reads. Others, `accuracies` included,
// are ignored.
type RawPlayer = { username?: string; rating?: number; result?: string };
type RawGame = {
  uuid?: string;
  pgn?: string;
  time_control?: string;
  time_class?: string;
  rated?: boolean;
  rules?: string;
  initial_setup?: string;
  end_time?: number;
  white?: RawPlayer;
  black?: RawPlayer;
};

// One SAN token and the clock comment that follows it.
type Token = { san: string; clockCs?: number };

const START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";

/**
 * Parses one game of a Chess.com monthly archive into the same `Game` as the Lichess parser.
 *
 * Chess.com `daily` becomes the `correspondence` speed. The game keeps no clock for daily games.
 * Chess.com sends no opening or division, so the analysis falls back to its defaults.
 *
 * @param raw - One entry of the archive's `games` list, already parsed from JSON.
 * @returns The game, or a skip with its reason.
 */
export function parseChesscomGame(raw: unknown): Game | SkippedGame {
  const game = raw as RawGame;
  if (typeof game !== "object" || game === null || typeof game.uuid !== "string") {
    return { reason: "missing-fields" };
  }
  const id = game.uuid;
  if (typeof game.pgn !== "string") return { id, reason: "missing-fields" };
  if (game.rules !== "chess") return { id, reason: "variant" };
  const fenHeader = /^\[FEN "([^"]*)"\]/m.exec(game.pgn)?.[1];
  if (!isStart(game.initial_setup) || !isStart(fenHeader)) return { id, reason: "from-position" };

  const tokens = readMovetext(game.pgn);
  if (tokens === undefined) return { id, reason: "illegal-move" };
  if (tokens.length === 0) return { id, reason: "no-moves" };
  const clock = readTimeControl(game.time_control);
  const moves = playMoves(tokens, clock !== undefined);
  if (!moves) return { id, reason: "illegal-move" };

  const winner = winnerOf(game);
  const loser = winner === "white" ? game.black : game.white;
  return {
    provider: "chesscom",
    id,
    rated: game.rated ?? false,
    speed: game.time_class === "daily" ? "correspondence" : (game.time_class ?? ""),
    perf: game.time_class ?? "",
    createdAt: (game.end_time ?? 0) * 1000,
    // The loser's result code, like `checkmated` or `timeout`. A draw has the same code on both sides.
    status: loser?.result ?? "",
    ...(winner ? { winner } : {}),
    players: { white: player(game.white), black: player(game.black) },
    division: {},
    ...(clock ? { clock } : {}),
    moves,
  };
}

// A missing setup means the start position. Only the first four FEN fields set the position.
function isStart(fen: string | undefined): boolean {
  if (fen === undefined) return true;
  return fen.split(" ").slice(0, 4).join(" ") === START_FEN.split(" ").slice(0, 4).join(" ");
}

// `180+2` gives 18000 and 200 cs. Daily games send `1/86400`, which has no clock.
function readTimeControl(text: string | undefined): Game["clock"] {
  const match = /^(\d+)(?:\+(\d+))?$/.exec(text ?? "");
  if (!match) return undefined;
  return { initialCs: Number(match[1]) * 100, incrementCs: Number(match[2] ?? 0) * 100 };
}

/**
 * Reads the SAN tokens of a PGN, each with the `%clk` of the comment after it.
 * chess.js `loadPgn` keys comments by position, so a repeated position would lose a clock.
 *
 * @param pgn - The PGN of one game, headers included.
 *
 * @returns The tokens, or undefined when the movetext holds a variation.
 */
function readMovetext(pgn: string): Token[] | undefined {
  const body = pgn
    .split("\n")
    .filter((line) => !line.startsWith("["))
    .join("\n");
  const tokens: Token[] = [];
  const pattern = /\{([^}]*)\}|;[^\n]*|(\()|(\S+)/g;
  for (const match of body.matchAll(pattern)) {
    const [, comment, variation, word] = match;
    if (variation) return undefined;
    if (comment !== undefined) {
      const last = tokens.at(-1);
      const clockCs = readClock(comment);
      if (last && clockCs !== undefined) last.clockCs = clockCs;
      continue;
    }
    if (word === undefined) continue;
    // Move numbers (`1.`, `1...`), NAGs (`$1`) and results are not moves.
    if (/^\d+\.+$/.test(word) || word.startsWith("$")) continue;
    if (["1-0", "0-1", "1/2-1/2", "*"].includes(word)) continue;
    const san = word.replace(/^\d+\.+/, "").replace(/[!?]+$/, "");
    if (san !== "") tokens.push({ san });
  }
  return tokens;
}

// `[%clk 0:02:59.9]` gives 17990. Integer math keeps tenths exact.
function readClock(comment: string): number | undefined {
  const match = /\[%clk (\d+):(\d+):(\d+)(?:\.(\d+))?\]/.exec(comment);
  if (!match) return undefined;
  const [, h, m, s, frac = ""] = match;
  const cs = Number(`${frac}00`.slice(0, 2));
  return Number(h) * 360000 + Number(m) * 6000 + Number(s) * 100 + cs;
}

// Returns undefined when a SAN is illegal, like `parseMoves` in the Lichess parser.
function playMoves(tokens: Token[], withClocks: boolean): Move[] | undefined {
  const chess = new Chess();
  const moves: Move[] = [];
  for (const [ply, token] of tokens.entries()) {
    const fenBefore = chess.fen();
    let played;
    try {
      played = chess.move(token.san);
    } catch {
      return undefined;
    }
    const move: Move = {
      ply,
      color: ply % 2 === 0 ? "white" : "black",
      san: played.san,
      uci: played.from + played.to + (played.promotion ?? ""),
      fenBefore,
    };
    // `%clk` is the mover's clock after the move, the same as Lichess `clocks[ply]`.
    if (withClocks && token.clockCs !== undefined) move.clockAfterCs = token.clockCs;
    moves.push(move);
  }
  return moves;
}

function winnerOf(game: RawGame): Color | undefined {
  if (game.white?.result === "win") return "white";
  if (game.black?.result === "win") return "black";
  return undefined;
}

function player(raw: RawPlayer | undefined): Player {
  const result: Player = {};
  if (raw?.username) {
    result.userId = raw.username.toLowerCase();
    result.name = raw.username;
  }
  if (raw?.rating !== undefined) result.rating = raw.rating;
  return result;
}
