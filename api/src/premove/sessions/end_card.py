"""End on a solve, tomorrow's question (design row D18): the arm, the pick and the question.

In the card arm, the end screen shows tomorrow's first position with one coach question.
The plain arm keeps the end screen as it was. Each user keeps one arm for 14 days from the
first end card. The question is a fixed template over stored engine facts. No LLM.
"""

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import Any
from uuid import UUID

from premove.sessions.candidates import (
    WINNING_MIN,
    anything_here,
    better_moves,
    conversion_misses,
    is_forcing,
)
from premove.sessions.schemas import EndArm, EndRating
from premove.sessions.types import Kind, MoveRow, PlannedItem
from premove_chess import mover_drop, side_to_move, win_chance

EVENT = "end_card"
"""The `events` name of one completed session's end card, both arms."""

TRIAL_DAYS = 14
"""Days from the first end card that the user keeps an arm."""

RATING_EVENT = "end_rating"
"""The `events` name of one end rating (design row D18b)."""

RATING_SHARE = 5
"""One session in this many asks for an end rating."""


@dataclass(frozen=True, slots=True)
class Tomorrow:
    """Tomorrow's first item and its coach question."""

    item: PlannedItem
    question: str


def end_card_arm(user_id: UUID) -> EndArm:
    """The user's arm. SHA-256 gives the same arm in every process."""
    digest = hashlib.sha256(f"d18/{user_id}".encode()).digest()
    return "card" if digest[0] % 2 == 0 else "plain"


def in_trial(first: date | None, day: date) -> bool:
    """True with no end card yet, or `day` under 14 local days after the first one."""
    return first is None or day < first + timedelta(days=TRIAL_DAYS)


def tomorrow_pick(moves: Sequence[MoveRow]) -> Tomorrow | None:
    """Picks the position that opens the next session, from the user's own moves.

    Conversion misses, better moves and quiet moves qualify. The which-blunder question
    needs its choice list, so it stays out. Order: newest game, a forcing best move, the
    larger win-chance drop, the lower ply.

    Returns:
        The item as a warm-up with its question, or None when no move qualifies.
    """
    rows: dict[tuple[UUID | None, int | None], MoveRow] = {(r.game_id, r.ply): r for r in moves}
    items = [*conversion_misses(moves), *better_moves(moves), *anything_here(moves)]
    if not items:
        return None

    def rank(item: PlannedItem) -> tuple[float, bool, float, int]:
        row = rows[(item.game_id, item.ply)]
        drop = mover_drop(row.epd, row.eval_before, row.eval_after)
        return (
            -row.played_at.timestamp(),
            not is_forcing(row.epd, row.best_move_uci),
            -drop,
            row.ply,
        )

    best = min(items, key=rank)
    row = rows[(best.game_id, best.ply)]
    return Tomorrow(replace(best, role="warm_up"), question(best.kind, row))


def question(kind: Kind, row: MoveRow) -> str:
    """The coach question. Each sentence states a stored fact about the move."""
    start = f"Move {(row.ply + 1) // 2} of a recent game."
    match kind:
        case "conversion":
            mover = side_to_move(row.epd)
            before = win_chance(row.eval_before, mover)
            if mover == "black":
                before = 100 - before
            if before >= WINNING_MIN:
                return f"{start} You were winning here. Which move keeps it?"
            return f"{start} The game was level here. Which move holds it?"
        case "better_move":
            return f"{start} A check, capture or promotion was better than your move. Which one?"
        case _:
            return f"{start} A quiet move was better than yours. Can you find it?"


def end_card_props(
    arm: EndArm, session_id: UUID, day: date, item_id: UUID | None, text: str | None
) -> dict[str, Any]:
    """The event props. The plain arm, or a card with no move, stores no item."""
    return {
        "session_id": str(session_id),
        "day": day.isoformat(),
        "arm": arm,
        "item_id": None if item_id is None else str(item_id),
        "question": text,
    }


def asks_rating(session_id: UUID) -> bool:
    """True for about 1 session in 5 (D18b). Per session, so both arms ask at one rate.

    SHA-256 needs no stored state and gives the same answer on reload and on the server. Four
    bytes keep the share within a hair of 1 in 5.
    """
    digest = hashlib.sha256(f"d18b/{session_id}".encode()).digest()
    return int.from_bytes(digest[:4]) % RATING_SHARE == 0


def rating_props(arm: EndArm, session_id: UUID, day: date, rating: EndRating) -> dict[str, Any]:
    """The end rating event props, with the session's D18 arm."""
    return {"session_id": str(session_id), "day": day.isoformat(), "arm": arm, "rating": rating}
