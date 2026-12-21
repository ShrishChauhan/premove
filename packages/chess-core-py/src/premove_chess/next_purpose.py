"""What a follow-up does, in one clause (c16k).

A purpose is stated only when the move itself does not already have it. On held-out study moves
the authors named the idea more often when the follow-up had it: 21 times for mate, 8 for a
passed pawn, 4 for castling, 3 for the centre and for trades, 2 for development.
"""

import chess

from premove_chess.pawn_ideas import advances_passer
from premove_chess.trades import TRADE_VALUES

CENTRE = (chess.D4, chess.E4, chess.D5, chess.E5)
PURPOSES = ("mates", "castles", "pushes_passer", "trades", "develops", "centre")
"""In the order they are tried."""


def _mates(board: chess.Board, move: chess.Move) -> bool:
    after = board.copy(stack=False)
    after.push(move)
    return after.is_checkmate()


def _trades(board: chess.Board, move: chess.Move) -> bool:
    """A piece takes a guarded piece of the same value."""
    taken, taker = board.piece_type_at(move.to_square), board.piece_type_at(move.from_square)
    if taken is None or taker is None or taker == chess.PAWN or not board.is_capture(move):
        return False
    after = board.copy(stack=False)
    after.push(move)
    back = any(m.to_square == move.to_square for m in after.legal_moves)
    return back and TRADE_VALUES[taken] == TRADE_VALUES[taker]


def _develops(board: chess.Board, move: chess.Move) -> bool:
    """A knight or bishop leaves the square it starts the game on, and the back rank."""
    piece = board.piece_at(move.from_square)
    if piece is None or piece.piece_type not in (chess.KNIGHT, chess.BISHOP):
        return False
    starts = chess.Board().pieces(piece.piece_type, piece.color)
    return move.from_square in starts and chess.square_rank(move.to_square) not in (0, 7)


def _centre(board: chess.Board, move: chess.Move) -> bool:
    return board.piece_type_at(move.from_square) == chess.PAWN and move.to_square in CENTRE


_RULES = {
    "mates": _mates,
    "castles": lambda board, move: board.is_castling(move),
    "pushes_passer": advances_passer,
    "trades": _trades,
    "develops": _develops,
    "centre": _centre,
}


def next_purpose(board: chess.Board, move: chess.Move, follow: chess.Move) -> str | None:
    """The first of `PURPOSES` that the follow-up has and the move has not.

    Args:
        board: The position before the move.
        move: A legal move of the side to move.
        follow: A legal move of the same side after the move and a pass.
    """
    passed = board.copy(stack=False)
    passed.push(move)
    passed.push(chess.Move.null())
    for name in PURPOSES:
        if _RULES[name](passed, follow) and not _RULES[name](board, move):
            return name
    return None


def clause(board: chess.Board, follow: chess.Move, purpose: str) -> str:
    """The purpose in words. `board` is the position after the move, or after the pass."""
    piece = chess.piece_name(board.piece_type_at(follow.from_square) or chess.PAWN)
    to = chess.square_name(follow.to_square)
    return {
        "mates": "which is checkmate",
        "castles": "which castles",
        "pushes_passer": f"which pushes the passed pawn to {to}",
        "trades": f"which starts an even trade on {to}",
        "develops": f"which develops the {piece}",
        "centre": f"which puts a pawn on {to} in the centre",
    }[purpose]
