import type { Color, Game } from "./types";

/**
 * Finds which side a Lichess user played.
 *
 * @param game - A parsed game.
 * @param username - The Lichess username, any case.
 * @returns The user's color, or undefined when the user did not play the game.
 */
export function userColor(game: Game, username: string): Color | undefined {
  const id = username.toLowerCase();
  if (game.players.white.userId === id) return "white";
  if (game.players.black.userId === id) return "black";
  return undefined;
}
