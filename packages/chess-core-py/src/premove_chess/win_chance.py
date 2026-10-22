"""Win chance from evals. A port of `packages/chess-core/src/win-chance.ts`."""

import math

from premove_chess.types import Color, Eval, Mate

# Lichess clamps evals to 1,000 cp before the logistic curve.
_MAX_CP = 1000
_CURVE = 0.00368208


def win_chance(value: Eval, side_to_move: Color) -> float:
    """Converts an eval to the chance to win, with the published Lichess formula.

    Args:
        value: The eval, from White's view.
        side_to_move: The side to move. It only decides who is mated at mate 0.

    Returns:
        White's win chance, from 0 to 100.
    """
    if isinstance(value, Mate):
        if value.mate == 0:
            return 0 if side_to_move == "white" else 100
        return 100 if value.mate > 0 else 0
    cp = max(-_MAX_CP, min(_MAX_CP, value.cp))
    return 50 + 50 * (2 / (1 + math.exp(-_CURVE * cp)) - 1)


def side_to_move(fen: str) -> Color:
    """Reads the side to move from a FEN.

    Args:
        fen: Any position.

    Returns:
        The side to move.
    """
    return "black" if fen.split(" ")[1] == "b" else "white"


def mover_drop(fen_before: str, eval_before: Eval, eval_after: Eval) -> float:
    """Measures how much win chance the mover lost with a move.

    Args:
        fen_before: The position before the move. Its side to move is the mover.
        eval_before: The best eval before the move, from White's view.
        eval_after: The eval after the played move, from White's view.

    Returns:
        The drop in points, from 0 to 100. Negative when the evals say the move gained.
    """
    mover = side_to_move(fen_before)
    other: Color = "black" if mover == "white" else "white"
    before = win_chance(eval_before, mover)
    after = win_chance(eval_after, other)
    return before - after if mover == "white" else after - before
