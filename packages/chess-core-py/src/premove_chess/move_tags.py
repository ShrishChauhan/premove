"""Engine and clock tags for one move. A port of `packages/chess-core/src/move-tags.ts`."""

from typing import Literal

from premove_chess.analysis_jobs import DEFAULT_MIDDLEGAME_PLY
from premove_chess.clock import CLOCK_BUCKET_LIMITS_S, move_budget_cs, time_left_cs, time_spent_cs
from premove_chess.types import Eval, Game, Line
from premove_chess.win_chance import mover_drop

INACCURACY_DROP = 5
"""Win-chance drop, in points, that makes a move an inaccuracy. Lichess uses the same level."""
MISTAKE_DROP = 10
"""Win-chance drop, in points, that makes a move a mistake."""
BLUNDER_DROP = 15
"""Win-chance drop, in points, that makes a move a blunder."""
CRITICAL_GAP = 10
"""Gap between the two best moves, in points, that makes a position critical."""
FLEXIBLE_GAP = 2
"""A gap under this many points makes a position flexible."""
FAST_SHARE = 0.5
"""A move faster than this share of the move budget is fast."""
SLOW_SHARE = 2
"""A move slower than this share of the move budget is slow."""

type ErrorClass = Literal["good", "inaccuracy", "mistake", "blunder"]
"""How much win chance a move lost."""

type Phase = Literal["opening", "middlegame", "endgame"]
"""The phase of the game at a move."""

type Criticality = Literal["critical", "obvious", "normal", "flexible", "forced"]
"""How many moves keep the eval.

Critical: only one good move. Obvious: a critical position whose best move is easy to see
(`split_obvious` in `board_tags.py`). Flexible: several good moves. Forced: one legal move.
Normal: the rest.
"""

type TimeUse = Literal["rushed-critical", "slow-flexible"]
"""A mismatch between time spent and how much the position needed it."""


def error_class(fen_before: str, eval_before: Eval, eval_after: Eval) -> ErrorClass:
    """Grades a move by the mover's drop in win chance, with the Lichess levels.

    Args:
        fen_before: The position before the move.
        eval_before: The best eval before the move, from White's view.
        eval_after: The eval after the played move, from White's view.

    Returns:
        The error class.
    """
    drop = mover_drop(fen_before, eval_before, eval_after)
    if drop >= BLUNDER_DROP:
        return "blunder"
    if drop >= MISTAKE_DROP:
        return "mistake"
    return "inaccuracy" if drop >= INACCURACY_DROP else "good"


def phase(game: Game, ply: int) -> Phase:
    """Finds the phase of a move from the Lichess division.

    Args:
        game: A parsed game.
        ply: The move's ply.

    Returns:
        The phase. Without a Lichess middlegame ply, the middlegame starts at ply 20.
    """
    middle, end = game.division.middle, game.division.end
    if end is not None and ply >= end:
        return "endgame"
    return (
        "middlegame"
        if ply >= (middle if middle is not None else DEFAULT_MIDDLEGAME_PLY)
        else "opening"
    )


def criticality(fen_before: str, lines: list[Line] | None) -> Criticality | None:
    """Measures how many moves keep the eval, from the gap between the two best lines.

    Args:
        fen_before: The position before the move. Its side to move is the mover.
        lines: The engine's top 2 lines before the move, best first.

    Returns:
        The criticality, or None when the move has no lines (Lichess evals).
    """
    if not lines:
        return None
    if len(lines) < 2:
        return "forced"
    # The gap is the drop the mover takes by playing the second-best move.
    gap = mover_drop(fen_before, lines[0].eval, lines[1].eval)
    if gap >= CRITICAL_GAP:
        return "critical"
    return "flexible" if gap < FLEXIBLE_GAP else "normal"


def time_use(game: Game, ply: int, position: Criticality | None) -> TimeUse | None:
    """Flags time spent that does not fit the position.

    Args:
        game: A parsed game.
        ply: The move's ply.
        position: The criticality of the position before the move.

    Returns:
        `rushed-critical` for a fast move on a critical position with 30 s or more left.
        `slow-flexible` for a slow move on a flexible position. None otherwise.
    """
    spent = time_spent_cs(game, ply)
    left = time_left_cs(game, ply)
    budget = move_budget_cs(game)
    if spent is None or left is None or budget is None:
        return None
    # Under 30 s the clock forces fast moves, so a fast move there is no choice.
    if (
        position == "critical"
        and spent < FAST_SHARE * budget
        and left >= CLOCK_BUCKET_LIMITS_S[0] * 100
    ):
        return "rushed-critical"
    if position == "flexible" and spent > SLOW_SHARE * budget:
        return "slow-flexible"
    return None
