"""Tablebase outcomes for positions with 7 pieces or fewer (G2b).

A tablebase holds the exact result of every such position with best play. This module has no
network code: the coach eval passes `premove_ml.tablebase.LichessTablebase`, tests pass
`DictTablebase`.
"""

from collections.abc import Mapping
from typing import Literal, Protocol

import chess

type Outcome = Literal["win", "draw", "loss"]
"""The result for the side to move, with best play by both sides."""

MAX_PIECES = 7
"""The Lichess tablebase covers positions with at most this many pieces, kings included."""

_CATEGORIES: dict[str, Outcome] = {
    "win": "win",
    "loss": "loss",
    "draw": "draw",
    # The 50-move rule turns these into draws in a real game.
    "cursed-win": "draw",
    "blessed-loss": "draw",
}


class Tablebase(Protocol):
    """Anything that gives the outcome of a position."""

    def probe(self, fen: str) -> Outcome | None:
        """The outcome for the side to move, or None when unknown."""
        ...


class DictTablebase:
    """Answers from a dict keyed by FEN. For tests."""

    def __init__(self, rows: Mapping[str, Outcome]) -> None:
        """Keep a copy of the rows."""
        self.rows = dict(rows)

    def probe(self, fen: str) -> Outcome | None:
        """The row for this FEN, or None."""
        return self.rows.get(fen)


def in_range(board: chess.Board) -> bool:
    """7 pieces or fewer and no castling rights, so the tablebase knows the position."""
    return len(board.piece_map()) <= MAX_PIECES and not board.castling_rights


def outcome(category: str) -> Outcome | None:
    """A Lichess tablebase category as an outcome. Unknown and maybe-categories give None."""
    return _CATEGORIES.get(category)


def flip(result: Outcome) -> Outcome:
    """The same outcome seen by the other side."""
    return "loss" if result == "win" else "win" if result == "loss" else "draw"


def probe(tablebase: Tablebase | None, board: chess.Board) -> Outcome | None:
    """The outcome for the side to move, or None out of range or with no tablebase."""
    if tablebase is None or not in_range(board):
        return None
    return tablebase.probe(board.fen())
