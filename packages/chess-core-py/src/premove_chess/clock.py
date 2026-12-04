"""Clock facts for one move. A port of `packages/chess-core/src/clock.ts`."""

from typing import Literal

from premove_chess.types import Game

CLOCK_BUCKET_LIMITS_S = (30, 120)
"""Edges of the time-left buckets, in seconds: under 30 s, 30 to 120 s, over 120 s."""

type ClockBucket = Literal["under-30s", "30-120s", "over-120s"]
"""How much time the mover had left before a move."""

# Lichess estimates a game at 40 moves: initial time plus 40 increments.
_ESTIMATED_MOVES = 40


def time_left_cs(game: Game, ply: int) -> int | None:
    """Reads the mover's clock before a move: the clock after their previous move.

    Args:
        game: A parsed game.
        ply: The move's ply.

    Returns:
        Centiseconds left, or None for a game without clocks.
    """
    if game.clock is None:
        return None
    if ply < 2:
        return game.clock.initial_cs
    if ply - 2 >= len(game.moves):
        return None
    return game.moves[ply - 2].clock_after_cs


def time_spent_cs(game: Game, ply: int) -> int | None:
    """Measures the time the mover spent on a move.

    Args:
        game: A parsed game.
        ply: The move's ply.

    Returns:
        Centiseconds spent, 0 or more, or None for a game without clocks.
    """
    left = time_left_cs(game, ply)
    after = game.moves[ply].clock_after_cs if 0 <= ply < len(game.moves) else None
    if game.clock is None or left is None or after is None:
        return None
    # Lichess adds the increment into the clock after a move, except on each side's first move.
    # Chess.com adds it on every move, the first included.
    first_move_increment = game.provider == "chesscom"
    increment = 0 if ply < 2 and not first_move_increment else game.clock.increment_cs
    # The export can store the initial clock a few centiseconds over, for example 30003.
    return max(0, left + increment - after)


def clock_bucket(game: Game, ply: int) -> ClockBucket | None:
    """Puts the time left before a move into a bucket.

    Args:
        game: A parsed game.
        ply: The move's ply.

    Returns:
        The bucket, or None for a game without clocks.
    """
    left = time_left_cs(game, ply)
    if left is None:
        return None
    low, high = CLOCK_BUCKET_LIMITS_S
    if left < low * 100:
        return "under-30s"
    return "30-120s" if left <= high * 100 else "over-120s"


def move_budget_cs(game: Game) -> float | None:
    """Gives the time a player can spend on an average move: the Lichess estimate over 40 moves.

    Args:
        game: A parsed game.

    Returns:
        Centiseconds per move, or None for a game without clocks.
    """
    if game.clock is None:
        return None
    return (game.clock.initial_cs + _ESTIMATED_MOVES * game.clock.increment_cs) / _ESTIMATED_MOVES
