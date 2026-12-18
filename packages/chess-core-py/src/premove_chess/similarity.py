"""Similarity keys for sibling positions (G7). Board and line only, no engine.

Two positions are siblings when they share a tactic theme and look alike: the same phase, the
same pieces and the same pawn structure. The keys reuse the existing detectors:
- `themes`: `themes.tag_line` on the solution line. Lichess labels never set it.
- `structures`: `structures.structures` (G5c), named from the solver's side.
- `material`: queens, rooks and minor pieces of each side, the solver first. Pawns and kings
  are left out, so near-equal middlegames still match.
- `phase`: from the pieces left and the move number. The Lichess division needs the whole
  game, and a puzzle has none.

The rating window is not a key. Retrieval filters on the stored puzzle rating.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import chess

from premove_chess.move_tags import Phase
from premove_chess.structures import structures
from premove_chess.themes import puzzle_start, tag_line

KEYS_VERSION = 1
"""Bump on any rule change here or in the reused detectors. The backfill recomputes older rows."""

ENDGAME_PIECES = 6
"""Queens, rooks, bishops and knights of both sides together. This many or fewer is an endgame."""

OPENING_MOVES = 12
"""The last move number of the opening, when the board is no endgame."""


MATE_PATTERNS = (
    "anastasiaMate", "arabianMate", "backRankMate", "balestraMate", "blindSwineMate",
    "bodenMate", "cornerMate", "doubleBishopMate", "dovetailMate", "epauletteMate",
    "hookMate", "killBoxMate", "morphysMate", "operaMate", "pillsburysMate",
    "smotheredMate", "swallowstailMate", "triangleMate", "vukovicMate",
)  # fmt: skip
MOTIFS = frozenset(
    {"advancedPawn", "attackingF2F7", "attraction", "capturingDefender", "castling"}
    | {"clearance", "defensiveMove", "deflection", "discoveredAttack", "discoveredCheck"}
    | {"doubleCheck", "enPassant", "exposedKing", "fork", "hangingPiece", "interference"}
    | {"intermezzo", "kingsideAttack", "pin", "promotion", "queensideAttack", "quietMove"}
    | {"sacrifice", "skewer", "trappedPiece", "underPromotion", "xRayAttack", "zugzwang"}
    | set(MATE_PATTERNS)
)
"""Lichess themes that name an idea. Length, result, phase, endgame type and source tags are out."""


@dataclass(frozen=True)
class Keys:
    """The similarity keys of one position and its solution line."""

    themes: tuple[str, ...]
    structures: tuple[str, ...]
    material: str
    phase: Phase


def motif_set(themes: Iterable[str]) -> frozenset[str]:
    """The Lichess themes of a puzzle that name an idea."""
    return frozenset(themes) & MOTIFS


def _side(board: chess.Board, color: chess.Color) -> str:
    queens = len(board.pieces(chess.QUEEN, color))
    rooks = len(board.pieces(chess.ROOK, color))
    minors = len(board.pieces(chess.BISHOP, color)) + len(board.pieces(chess.KNIGHT, color))
    return "Q" * queens + "R" * rooks + "M" * minors


def material_signature(board: chess.Board, side: chess.Color) -> str:
    """Pieces of `side`, then "v", then the other side's: Q, R and M (minor) per piece."""
    return f"{_side(board, side)}v{_side(board, not side)}"


def board_phase(board: chess.Board) -> Phase:
    """Endgame by pieces left, else opening up to `OPENING_MOVES`, else middlegame."""
    pieces = chess.popcount(board.queens | board.rooks | board.bishops | board.knights)
    if pieces <= ENDGAME_PIECES:
        return "endgame"
    return "opening" if board.fullmove_number <= OPENING_MOVES else "middlegame"


def similarity_keys(board: chess.Board, line: Sequence[str]) -> Keys:
    """The keys of a position with the solver to move.

    Args:
        board: The position. It is not changed. Set `fullmove_number` for an EPD.
        line: The solution line in UCI, solver first.

    Returns:
        The keys. Themes and structures are sorted. A structure reads "<kind>:own" when the
        solver holds it, else "<kind>:enemy".

    Raises:
        ValueError: A move is not legal. The message holds no position.
    """
    solver = board.turn
    held = sorted(f"{s.kind}:{'own' if s.color == solver else 'enemy'}" for s in structures(board))
    return Keys(
        themes=tuple(sorted(tag_line(board, line))),
        structures=tuple(held),
        material=material_signature(board, solver),
        phase=board_phase(board),
    )


def puzzle_keys(fen: str, moves: str | Sequence[str]) -> Keys:
    """The keys of a Lichess puzzle. Plays `Moves[0]` first, as `themes.tag_puzzle` does.

    Raises:
        ValueError: The FEN is invalid or a move is not legal. The message holds no position.
    """
    board, line = puzzle_start(fen, moves)
    return similarity_keys(board, line)
