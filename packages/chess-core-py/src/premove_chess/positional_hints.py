"""c9 PR B: the facts behind the positional hint ladder (Aagaard's three questions).

Each rung names one certified fact or is skipped. Weak pawns use the G5a pawn detectors,
which passed the G5d precision labels. The worst piece counts safe squares. The opponent's
idea comes from a null-move search the caller runs.
"""

from dataclasses import dataclass

import chess

from premove_chess.concepts import SEE_VALUES, see
from premove_chess.pawn_contrast import KINDS, PawnWeakness, pawn_weaknesses
from premove_chess.types import Eval
from premove_chess.win_chance import win_chance

MAX_PAWNS = 3
"""Weak pawns named at most."""
IDEA_POINTS = 2.0
"""The least win-chance loss, in points, that makes the null-move reply an idea."""
PIECES = (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)
"""Pieces the worst-piece rung compares, in tie order."""


@dataclass(frozen=True)
class WorstPiece:
    """The mover's piece on `square` with the fewest safe squares (`safe`)."""

    square: chess.Square
    piece: chess.PieceType
    safe: int


@dataclass(frozen=True)
class Idea:
    """The opponent's best move if the mover passed, and the mover's win-chance loss."""

    uci: str
    san: str
    loss: float


def weak_pawns(board: chess.Board) -> list[PawnWeakness]:
    """The opponent's isolated, doubled and backward pawns, else the mover's own.

    Passed pawns are left out. A square shows once, with its first kind in `KINDS` order.
    At most `MAX_PAWNS`, by kind, then square.
    """
    kinds = list(KINDS)
    for color in (not board.turn, board.turn):
        found = sorted(pawn_weaknesses(board, color), key=lambda w: (kinds.index(w.kind), w.square))
        unique: list[PawnWeakness] = []
        for w in found:
            if all(u.square != w.square for u in unique):
                unique.append(w)
        if unique:
            return unique[:MAX_PAWNS]
    return []


def safe_squares(board: chess.Board, square: chess.Square) -> list[chess.Square]:
    """Squares the mover's piece on `square` can move to without losing material.

    Safe means the opponent's best capture sequence on the new square (`see`) wins no more
    than the move took. By square.
    """
    out = []
    for move in board.legal_moves:
        if move.from_square != square:
            continue
        taken = board.piece_at(move.to_square)
        gain = SEE_VALUES[taken.piece_type] if taken and board.is_capture(move) else 0
        after = board.copy(stack=False)
        after.push(move)
        if see(after, move.to_square, after.turn) <= gain:
            out.append(move.to_square)
    return sorted(set(out))


def worst_piece(board: chess.Board) -> WorstPiece | None:
    """The mover's knight, bishop, rook or queen with the fewest safe squares.

    Ties go to the piece earlier in `PIECES`, then the lower square. None with no such piece.
    """
    found = [
        WorstPiece(s, kind, len(safe_squares(board, s)))
        for kind in PIECES
        for s in chess.scan_forward(board.pieces_mask(kind, board.turn))
    ]
    return min(found, key=lambda w: (w.safe, PIECES.index(w.piece), w.square), default=None)


def opponent_idea(fen: str, real: Eval, null_uci: str, null_eval: Eval) -> Idea | None:
    """The opponent's reply if the mover passed, when it costs `IDEA_POINTS` or more.

    Args:
        fen: The real position. Its side to move is the mover.
        real: The eval of the real position, from White's view.
        null_uci: The engine's best move in the null-move position.
        null_eval: The eval of the null-move position, from White's view.

    Returns:
        The idea, or None in check, for an illegal move or a smaller loss.
    """
    board = chess.Board(fen)
    if board.is_check():
        return None
    mover = board.turn
    board.push(chess.Move.null())
    move = chess.Move.from_uci(null_uci)
    if not board.is_legal(move):
        return None

    def mover_chance(value: Eval, to_move: chess.Color) -> float:
        white = win_chance(value, "white" if to_move else "black")
        return white if mover == chess.WHITE else 100 - white

    loss = mover_chance(real, mover) - mover_chance(null_eval, not mover)
    if loss < IDEA_POINTS:
        return None
    return Idea(null_uci, board.san(move), loss)
