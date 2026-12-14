"""The game receipt (design row D2): where the hanging-pieces cue came up in a real game.

A move counts only when the engine grade and the board detector agree. Held: a piece of
the mover was loose before the move, none is loose after it, and the engine grades the
move good. Missed: the engine grades it an inaccuracy or worse and a piece is loose after
it, the stored `motif:hangs-piece` rule. Every other move is not counted.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

import chess

from premove_chess import PIECE_VALUES, Color, ErrorClass, hanging_pieces

type Outcome = Literal["held", "missed"]
"""Whether the cue held at that move."""


@dataclass(frozen=True, slots=True)
class ReceiptMove:
    """One analyzed owner move after the user's first completed session.

    Attributes:
        game_id: The game.
        played_at: When the game was played.
        speed: The game's speed, such as `blitz`.
        ply: The stored ply. 1 is White's first move.
        epd: The position before the move. Its side to move is the owner.
        move_uci: The move the owner played.
        error: The stored engine grade.
    """

    game_id: UUID
    played_at: datetime
    speed: str
    ply: int
    epd: str
    move_uci: str
    error: ErrorClass


@dataclass(frozen=True, slots=True)
class Moment:
    """A move where the cue came up.

    Attributes:
        move: The stored move.
        outcome: Held or missed.
        piece: The loose piece, such as `knight`. The most valuable one when several are.
        square: Its square: before the move when held, after it when missed.
        san: The move in SAN.
        fen_after: The position after the move.
        color: The owner's side.
        move_number: The move number, as a score sheet counts it.
    """

    move: ReceiptMove
    outcome: Outcome
    piece: str
    square: str
    san: str
    fen_after: str
    color: Color
    move_number: int


@dataclass(frozen=True, slots=True)
class Receipt:
    """The moment to show and the sample beside it.

    Attributes:
        shown: The moment the home card shows.
        games: The games read, at most 5.
        came_up: Every moment in those games.
        held: The held moments among them.
    """

    shown: Moment
    games: int
    came_up: int
    held: int


def moment(move: ReceiptMove) -> Moment | None:
    """Classifies one owner move. None when the cue did not clearly come up."""
    board = chess.Board(move.epd)
    color: Color = "white" if board.turn == chess.WHITE else "black"
    before = hanging_pieces(board.fen(), color)
    played = chess.Move.from_uci(move.move_uci)
    san = board.san(played)
    board.push(played)
    after = hanging_pieces(board.fen(), color)
    if move.error != "good" and after:
        outcome: Outcome = "missed"
        piece, square = _most_valuable(board, after)
    elif move.error == "good" and before and not after:
        outcome = "held"
        piece, square = _most_valuable(chess.Board(move.epd), before)
    else:
        return None
    return Moment(
        move=move,
        outcome=outcome,
        piece=piece,
        square=square,
        san=san,
        fen_after=board.fen(),
        color=color,
        move_number=(move.ply + 1) // 2,
    )


def build_receipt(moves: Sequence[ReceiptMove]) -> Receipt | None:
    """Builds the receipt from the owner's moves, newest game first, in ply order.

    The newest game with a moment shows. In it, the first miss shows, else the first held
    moment, so the receipt never hides a miss. None when no move is a moment.
    """
    moments = [found for found in map(moment, moves) if found is not None]
    if not moments:
        return None
    newest = moments[0].move.game_id
    in_game = [found for found in moments if found.move.game_id == newest]
    shown = next((found for found in in_game if found.outcome == "missed"), in_game[0])
    return Receipt(
        shown=shown,
        games=len({move.game_id for move in moves}),
        came_up=len(moments),
        held=sum(found.outcome == "held" for found in moments),
    )


def _most_valuable(board: chess.Board, squares: list[str]) -> tuple[str, str]:
    # `squares` is sorted, and max keeps the first of equal values.
    def value(square: str) -> float:
        piece = board.piece_at(chess.parse_square(square))
        return PIECE_VALUES[piece.symbol().lower()] if piece else 0

    square = max(squares, key=value)
    piece = board.piece_at(chess.parse_square(square))
    name = chess.piece_name(piece.piece_type) if piece else "piece"
    return name, square
