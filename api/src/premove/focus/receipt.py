"""The game receipt (design row D2): where the hanging-pieces cue came up in a real game.

A move counts only when the engine grade and the board detector agree. Loose means the
other side has a legal capture of the piece that wins material by SEE
(`premove_chess.relations.hanging`), so pins and checks count. Held: a piece of the mover
was loose before the move, none is loose after it, and the engine grades the move good. A
Held move names a piece it captured when taking back wins nothing.
Missed: the engine grades it an inaccuracy or worse, and the best capture of a loose piece
after it wins more than the move took and at least `MIN_GAIN` pawns. A trade is not a miss.
Every other move is not counted. Rules and audits: `plans/d2c-receipt-fix.md` and
`plans/d2d-receipt-margin.md`.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

import chess

from premove_chess import Color, ErrorClass
from premove_chess.relations import VALUES, Hanging, hanging, threatened, win

type Outcome = Literal["held", "missed"]
"""Whether the cue held at that move."""

MIN_GAIN = 2
"""The least a missed piece must lose, in pawns. A 1-pawn margin reads as a trade (D2d)."""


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
        took: Held only: the piece the move captured, when taking back wins nothing.
    """

    move: ReceiptMove
    outcome: Outcome
    piece: str
    square: str
    san: str
    fen_after: str
    color: Color
    move_number: int
    took: str | None = None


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
    before = threatened(board, board.turn)
    played = chess.Move.from_uci(move.move_uci)
    san = board.san(played)
    took = _took(board, played)
    victim = board.piece_type_at(played.to_square) or (
        chess.PAWN if board.is_en_passant(played) else None
    )
    board.push(played)
    after = hanging(board)
    lost = [h for h in after if h.gain >= MIN_GAIN]
    free = None
    if move.error != "good" and max((h.gain for h in lost), default=0) > took:
        outcome: Outcome = "missed"
        piece, square = _most_valuable(lost)
    elif move.error == "good" and before and not after:
        outcome = "held"
        piece, square = _most_valuable(before)
        if victim and win(board, played.to_square) == 0:
            free = chess.piece_name(victim)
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
        took=free,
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


def _took(board: chess.Board, played: chess.Move) -> int:
    """Pawns the move takes: the captured piece plus any promotion gain."""
    took = VALUES[chess.PAWN] if board.is_en_passant(played) else 0
    if board.is_capture(played) and (victim := board.piece_type_at(played.to_square)):
        took = VALUES[victim]
    if played.promotion:
        took += VALUES[played.promotion] - VALUES[chess.PAWN]
    return took


def _most_valuable(loose: list[Hanging]) -> tuple[str, str]:
    # Sort by square name, and max keeps the first of equal values.
    by_name = sorted(loose, key=lambda h: chess.square_name(h.square))
    top = max(by_name, key=lambda h: VALUES[h.piece])
    return chess.piece_name(top.piece), chess.square_name(top.square)
