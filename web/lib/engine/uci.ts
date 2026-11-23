import type { Eval } from "@premove/chess-core";

/** A score from the side to move: centipawns, or moves to mate (negative when getting mated). */
export type Score = { cp: number } | { mate: number };

/** The useful fields of one UCI `info` line that carries a score. */
export type InfoLine = {
  depth: number;
  multipv: number;
  score: Score;
  nodes: number;
  /** First move of the principal variation, in UCI notation. */
  move: string;
  /** The whole principal variation, in UCI notation. `pv[0]` equals `move`. */
  pv: string[];
};

/**
 * Parses a UCI `info` line.
 *
 * @param line - One line of engine output.
 * @returns The parsed fields, or null when the line has no score and PV.
 */
export function parseInfo(line: string): InfoLine | null {
  const words = line.trim().split(/\s+/);
  if (words[0] !== "info" || words[1] === "string") return null;
  const info: Partial<InfoLine> = { multipv: 1 };
  for (let i = 1; i < words.length; i++) {
    const word = words[i];
    if (word === "depth") info.depth = Number(words[++i]);
    else if (word === "multipv") info.multipv = Number(words[++i]);
    else if (word === "nodes") info.nodes = Number(words[++i]);
    else if (word === "score") {
      const kind = words[++i];
      const value = Number(words[++i]);
      info.score = kind === "mate" ? { mate: value } : { cp: value };
    } else if (word === "pv") {
      // The PV runs to the end of the line.
      info.pv = words.slice(i + 1);
      info.move = info.pv[0];
      break;
    }
  }
  if (info.score === undefined || info.move === undefined) return null;
  return info as InfoLine;
}

/**
 * Parses a UCI `bestmove` line.
 *
 * @param line - One line of engine output.
 * @returns The move, null for `bestmove (none)`, or undefined for any other line.
 */
export function parseBestMove(line: string): string | null | undefined {
  const words = line.trim().split(/\s+/);
  if (words[0] !== "bestmove") return undefined;
  return words[1] === "(none)" ? null : words[1];
}

/**
 * Turns a score from the side to move into an eval from White's view.
 *
 * @param score - The engine score for the position.
 * @param fen - The position the engine searched.
 * @returns The eval in the chess-core form, as Lichess sends it.
 */
export function toWhiteEval(score: Score, fen: string): Eval {
  const sign = fen.split(" ")[1] === "b" ? -1 : 1;
  // `|| 0` turns -0 into 0, so a flipped mate 0 stays mate 0.
  if ("mate" in score) return { kind: "mate", mate: sign * score.mate || 0 };
  return { kind: "cp", cp: sign * score.cp || 0 };
}
