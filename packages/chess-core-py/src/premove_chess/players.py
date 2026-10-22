"""Player lookup. A port of `packages/chess-core/src/players.ts`."""

from premove_chess.types import Color, Game


def user_color(game: Game, username: str) -> Color | None:
    """Finds which side a Lichess user played.

    Args:
        game: A parsed game.
        username: The Lichess username, any case.

    Returns:
        The user's color, or None when the user did not play the game.
    """
    user_id = username.lower()
    if game.players.white.user_id == user_id:
        return "white"
    if game.players.black.user_id == user_id:
        return "black"
    return None
