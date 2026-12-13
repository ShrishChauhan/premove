"""Pawn structure classes from the pawns alone (G5c).

Board only, no engine. Each class names the side that holds it. Both sides are checked, and
the result is a sorted list of plain data. Each pattern is written for White. Black uses the
same pattern with ranks flipped.

Definitions follow the pawn diagrams of the Wikipedia "Pawn structure" article
(https://en.wikipedia.org/wiki/Pawn_structure) and the Chessprogramming wiki
(https://www.chessprogramming.org/):
- Isolated queen's pawn (Queen's Gambit and Giuoco Piano isolani): a d-pawn on d4 or d5 with
  no own pawn on the c or e file, and no enemy d-pawn to block it (G5e). Isolated Pawn on the
  wiki.
- Hanging Pawns: an open, half-isolated duo. Own pawns on c4 and d4, no own pawn on the b or
  e file, no enemy pawn on the c or d file.
- Carlsbad: own d4 and e2 or e3 with no c-pawn, against enemy c6 or c7 and d5 with no e-pawn.
- Maroczy Bind: own c4 and e4 with no d-pawn, against no enemy c-pawn and an enemy d-pawn on
  d6 or d7 (G5e). The Hedgehog counts.
- Stonewall: own d4, e3 and f4.
- e5-chain (French): own d4 and e5 against enemy d5 and e6.
- d5-chain (King's Indian): own d5 and e4 against enemy d6 and e5.
- Modern Benoni: own d5 and e4 against enemy c5 and d6 with no e-pawn.
- Caro and Slav formations: own c3 and e3 with no d-pawn, against enemy d5. In games Black holds
  it with c6 and e6 against White d4.
Open and closed centres are left out. `board_tags.center` classifies them.
No class is named in an endgame (G5e): queens off and either side with `STRUCTURE_PIECES` or
fewer pieces. The classes are opening and middlegame plans. Each concept has its own threshold.
"""

from dataclasses import dataclass

import chess

from premove_chess.concepts import few_pieces

STRUCTURE_PIECES = 2
"""With queens off, a side with this many pieces or fewer, kings and pawns aside, ends the plan."""


@dataclass(frozen=True)
class Structure:
    """The class `kind` held by `color`."""

    kind: str
    color: chess.Color


@dataclass(frozen=True)
class _Pattern:
    """Pawn squares as White sees them. "e2|e3" means either square."""

    own: tuple[str, ...] = ()
    enemy: tuple[str, ...] = ()
    no_own: str = ""
    no_enemy: str = ""


_PATTERNS = {
    "benoni": _Pattern(own=("d5", "e4"), enemy=("c5", "d6"), no_enemy="e"),
    "carlsbad": _Pattern(own=("d4", "e2|e3"), enemy=("d5", "c6|c7"), no_own="c", no_enemy="e"),
    "caro-slav": _Pattern(own=("c3", "e3"), enemy=("d5",), no_own="d"),
    "french-chain": _Pattern(own=("d4", "e5"), enemy=("d5", "e6")),
    "hanging-pawns": _Pattern(own=("c4", "d4"), no_own="be", no_enemy="cd"),
    "iqp": _Pattern(own=("d4|d5",), no_own="ce", no_enemy="d"),
    "kings-indian-chain": _Pattern(own=("d5", "e4"), enemy=("d6", "e5")),
    "maroczy": _Pattern(own=("c4", "e4"), enemy=("d6|d7",), no_own="d", no_enemy="c"),
    "stonewall": _Pattern(own=("d4", "e3", "f4")),
}

KINDS = tuple(_PATTERNS)
"""Every class, sorted."""


def _has(board: chess.Board, side: chess.Color, squares: str, holder: chess.Color) -> bool:
    """A pawn of `side` stands on one of `squares`, flipped when Black holds the pattern."""
    for name in squares.split("|"):
        square = chess.parse_square(name)
        if holder == chess.BLACK:
            square = chess.square_mirror(square)
        if board.piece_at(square) == chess.Piece(chess.PAWN, side):
            return True
    return False


def _no_pawns(board: chess.Board, side: chess.Color, files: str) -> bool:
    pawns = board.pieces_mask(chess.PAWN, side)
    return all(not pawns & chess.BB_FILES[chess.FILE_NAMES.index(f)] for f in files)


def _holds(board: chess.Board, pattern: _Pattern, color: chess.Color) -> bool:
    return (
        all(_has(board, color, s, color) for s in pattern.own)
        and all(_has(board, not color, s, color) for s in pattern.enemy)
        and _no_pawns(board, color, pattern.no_own)
        and _no_pawns(board, not color, pattern.no_enemy)
    )


def structures(board: chess.Board) -> list[Structure]:
    """Every class either side holds, sorted by kind, White first. None in an endgame."""
    if few_pieces(board, STRUCTURE_PIECES, either=True):
        return []
    return [
        Structure(kind, color)
        for kind, pattern in _PATTERNS.items()
        for color in (chess.WHITE, chess.BLACK)
        if _holds(board, pattern, color)
    ]
