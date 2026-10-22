"""Board tags that read only the position. A port of `packages/chess-core/src/board-tags.ts`."""

import math
from typing import Literal, Protocol

import chess

from premove_chess.move_tags import Criticality
from premove_chess.types import Color

PIECE_VALUES: dict[str, float] = {"p": 1, "n": 3, "b": 3, "r": 5, "q": 9, "k": math.inf}
"""Piece values in pawns. The king counts as priceless: it can never take a defended piece."""
OPEN_CENTER_MAX_PAWNS = 2
"""An unblocked center with at most this many pawns on the d and e files is open."""
CHECK_EVASION_MAX_MOVES = 2
"""A check evasion is obvious only when the mover has at most this many legal moves."""

type Center = Literal["open", "closed", "mixed"]
"""The pawn structure in the center, from the pawns on the d and e files."""


class PreviousMove(Protocol):
    """The opponent's last move, for the recapture rule. A `Move` fits."""

    @property
    def uci(self) -> str:
        """The move in UCI notation."""
        ...

    @property
    def san(self) -> str:
        """The move in SAN."""
        ...


_CENTER_FILES = ("d", "e")
_PIECES_THAT_HANG = (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)


def _target(uci: str) -> str:
    return uci[2:4]


def _value(piece_type: chess.PieceType) -> float:
    return PIECE_VALUES[chess.piece_symbol(piece_type)]


def center(fen: str) -> Center:
    """Classifies the center from the pawns on the d and e files.

    Args:
        fen: Any position.

    Returns:
        `closed` when a white and a black pawn block each other on the d or e file. `open` when no
        pawns block and at most `OPEN_CENTER_MAX_PAWNS` stand on those files. `mixed` otherwise.
    """
    board = chess.Board(fen)
    pawns = 0
    for file in _CENTER_FILES:
        for rank in range(1, 9):
            piece = board.piece_at(chess.parse_square(f"{file}{rank}"))
            if piece is None or piece.piece_type != chess.PAWN:
                continue
            pawns += 1
            # A block: the black pawn stands one square in front of the white pawn.
            ahead = board.piece_at(chess.parse_square(f"{file}{rank + 1}")) if rank < 8 else None
            if (
                piece.color == chess.WHITE
                and ahead is not None
                and ahead.piece_type == chess.PAWN
                and ahead.color == chess.BLACK
            ):
                return "closed"
    return "open" if pawns <= OPEN_CENTER_MAX_PAWNS else "mixed"


def hanging_pieces(fen: str, color: Color) -> list[str]:
    """Lists the pieces of one side that the other side can win.

    Args:
        fen: Any position. The side to move does not matter.
        color: The side whose pieces to check.

    Returns:
        Squares of knights, bishops, rooks and queens that are attacked, and either undefended or
        attacked by a cheaper piece. Sorted. Pins are ignored: a pinned piece still attacks and
        defends.
    """
    board = chess.Board(fen)
    side = color == "white"
    squares: list[str] = []
    for square, piece in board.piece_map().items():
        if piece.color != side or piece.piece_type not in _PIECES_THAT_HANG:
            continue
        attackers = board.attackers(not side, square)
        if not attackers:
            continue
        defended = bool(board.attackers(side, square))
        cheapest = min(_value(board.piece_type_at(s) or chess.KING) for s in attackers)
        if not defended or cheapest < _value(piece.piece_type):
            squares.append(chess.square_name(square))
    return sorted(squares)


def hangs_piece(fen_after: str) -> bool:
    """Checks whether a move left one of the mover's pieces hanging.

    Args:
        fen_after: The position after the move. The mover is the side not to move.

    Returns:
        True when the mover has a hanging piece. It may have hung before the move.
    """
    mover: Color = "black" if chess.Board(fen_after).turn == chess.WHITE else "white"
    return len(hanging_pieces(fen_after, mover)) > 0


def missed_capture(fen_before: str, played_uci: str, best_uci: str) -> bool:
    """Checks whether the mover skipped a free piece that the engine would take.

    Args:
        fen_before: The position before the move.
        played_uci: The move played.
        best_uci: The engine's best move.

    Returns:
        True when the best move takes a hanging piece and the played move lands elsewhere.
    """
    opponent: Color = "black" if chess.Board(fen_before).turn == chess.WHITE else "white"
    square = _target(best_uci)
    return square in hanging_pieces(fen_before, opponent) and _target(played_uci) != square


def split_obvious(
    position: Criticality | None,
    fen_before: str,
    best_uci: str,
    previous: PreviousMove | None = None,
) -> Criticality | None:
    """Splits critical positions into obvious and true critical ones.

    Args:
        position: The criticality of the position before the move.
        fen_before: The position before the move.
        best_uci: The engine's best move.
        previous: The opponent's last move. Without it, the recapture rule is skipped.

    Returns:
        `obvious` for a critical position whose best move is easy to see: a check evasion with at
        most `CHECK_EVASION_MAX_MOVES` legal moves, a recapture, or the only legal capture. Any
        other value comes back unchanged.
    """
    if position != "critical":
        return position
    board = chess.Board(fen_before)
    moves = list(board.legal_moves)
    if board.is_check() and len(moves) <= CHECK_EVASION_MAX_MOVES:
        return "obvious"
    # The square the opponent just captured on now holds their piece, so landing there takes it back.
    if previous is not None and "x" in previous.san and _target(previous.uci) == _target(best_uci):
        return "obvious"
    captures = [m for m in moves if board.is_capture(m)]
    if len(captures) == 1 and captures[0].uci() == best_uci:
        return "obvious"
    return "critical"
