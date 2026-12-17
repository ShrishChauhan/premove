"""Loss review (row G13): the arm and the critical moments of a lost game.

After an imported loss, the review arm is offered a 2-minute review: the game's critical
moments as an extra session. The control arm gets no offer. Both arms log the offer.
Plan: `plans/g13-loss-review.md`.
"""

import hashlib
from collections.abc import Iterable
from typing import Literal
from uuid import UUID

from premove.sessions.candidates import is_conversion_miss, is_forcing
from premove.sessions.types import Kind, MoveRow, PlannedItem
from premove_chess import mover_drop

type ReviewArm = Literal["review", "control"]

EVENT = "loss_review_offer"
"""Logged once per user and lost game, in both arms and with the flag off."""

REVIEW_ITEMS = 2
"""Positions per review, about 2 minutes."""

KEY_PREFIX = "loss-review:"
"""A review session's `sessions.concept_key` starts with this, then the game id."""


def review_arm(user_id: UUID) -> ReviewArm:
    """The user's arm. SHA-256 gives the same arm in every process."""
    digest = hashlib.sha256(f"g13/{user_id}".encode()).digest()
    return "review" if digest[0] % 2 == 0 else "control"


def review_key(game_id: UUID) -> str:
    """The `sessions.concept_key` of one game's review."""
    return f"{KEY_PREFIX}{game_id}"


def critical_moments(moves: Iterable[MoveRow]) -> list[PlannedItem]:
    """Picks the critical moments of one game: its mistakes and blunders, largest drop first.

    The drop is the mover's win chance lost (`mover_drop`). Ties go to the lower ply. Each
    item asks for the engine's best move, with the planner's kind.

    Args:
        moves: The owner's analyzed moves of one game.

    Returns:
        Up to 2 core items, or an empty list when the game has no mistake or blunder.
    """
    errors = [row for row in moves if row.error in ("mistake", "blunder")]
    errors.sort(key=lambda row: (-mover_drop(row.epd, row.eval_before, row.eval_after), row.ply))
    return [_item(row) for row in errors[:REVIEW_ITEMS]]


def _item(row: MoveRow) -> PlannedItem:
    kind: Kind = "anything_here"
    if is_conversion_miss(row):
        kind = "conversion"
    elif is_forcing(row.epd, row.best_move_uci):
        kind = "better_move"
    return PlannedItem(
        role="core",
        kind=kind,
        source="user_game",
        epd=row.epd,
        solution_uci=(row.best_move_uci,),
        themes=row.tags,
        game_id=row.game_id,
        ply=row.ply,
    )
