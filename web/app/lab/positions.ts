import { Chess } from "chess.js";

/** The fields of a Lichess games-export ndjson line that the lab reads. */
export type LichessGame = {
  id: string;
  /** SAN moves separated by spaces. */
  moves: string;
  players: { white: { user?: { id: string } }; black: { user?: { id: string } } };
  /** First ply of the middlegame and the endgame. Lichess omits it for some games. */
  division?: { middle?: number; end?: number };
  /** Lichess eval after each ply. Present only for games someone analyzed. */
  analysis?: { eval?: number; mate?: number }[];
};

/** A position before one of the user's moves. */
export type UserPosition = { gameId: string; ply: number; fen: string; san: string };

// Without division, treat the first 20 plies as opening.
const DEFAULT_MIDDLEGAME_PLY = 20;

/**
 * Lists the positions where the user was to move, from the middlegame on.
 *
 * @param game - One game from the Lichess export.
 * @param username - The Lichess username, any case.
 * @returns One entry per user move. Moves Lichess already evaluated are skipped.
 */
export function userPositions(game: LichessGame, username: string): UserPosition[] {
  const id = username.toLowerCase();
  const { white, black } = game.players;
  const side = white.user?.id === id ? 0 : black.user?.id === id ? 1 : -1;
  if (side === -1) return [];
  const start = game.division?.middle ?? DEFAULT_MIDDLEGAME_PLY;
  const chess = new Chess();
  const positions: UserPosition[] = [];
  game.moves.split(" ").forEach((san, ply) => {
    const lichessEval = game.analysis?.[ply];
    const evaluated = lichessEval?.eval !== undefined || lichessEval?.mate !== undefined;
    if (ply % 2 === side && ply >= start && !evaluated) {
      positions.push({ gameId: game.id, ply, fen: chess.fen(), san });
    }
    chess.move(san);
  });
  return positions;
}
