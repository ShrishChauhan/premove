"""Watch the first one (design row D23): the arm, the rating band, the example pick.

The first item of a tactics card new to the user is a worked example in the example arm. The
coach plays its stored line, and the idea line is the D21 detector sentence. The next item of
the card is the user's. Plan: `plans/d23-worked-example.md`.
"""

import hashlib
from collections.abc import Sequence
from datetime import date, timedelta
from typing import Any, Literal
from uuid import UUID

from premove.concepts.naming import FOUND, name_target
from premove.sessions.schemas import TodayItem, TodaySession, WorkedExample, WorkedSent

type WorkedArm = Literal["example", "plain"]
"""Example shows the first item of a new card as a worked example. Plain does not."""

type WorkedMode = Literal["watched", "known", "played"]
"""How the first item of a card went: watched, "I know this one", or played as usual."""

EVENT = "worked_item"
"""The `events` name of an attempt on a card's first item and its later items, both arms."""

TRIAL_DAYS = 21
"""Days from the user's first `worked_item` event in which a card can start."""

FOLLOW_DAYS = 14
"""Days from a card's first item in which its later items are logged."""

LINE_KINDS = frozenset({"puzzle", "better_move"})
"""Kinds whose stored solution is a line to play. Other kinds ask a different question."""

BASIC_ABOVE: dict[str, int] = {
    "mate-in-1": 1200,
    "hanging-piece": 1200,
    "fork": 1500,
    "pin": 1500,
    "mate-in-2": 1500,
    "back-rank-mate": 1500,
    "skewer": 1800,
    "discovered-attack": 1800,
    "double-check": 1800,
    "trapped-piece": 1800,
}
"""The Lichess-scale rating above which a card's idea is basic, so the example is skipped.

From `docs/product/coaching-and-curriculum.md`: missed tactics decide most games at about
1200 to 1800, and basic mates come early. Single-move patterns get the bottom of that band,
common two-piece patterns the middle, and line patterns the top.
"""


def worked_arm(user_id: UUID, key: str) -> WorkedArm:
    """The arm of one user and card. SHA-256 gives the same arm in every process."""
    digest = hashlib.sha256(f"d23/{user_id}/{key}".encode()).digest()
    return "example" if digest[0] % 2 == 0 else "plain"


def in_trial(first: date | None, day: date) -> bool:
    """True with no event yet, or `day` under 21 local days after the first one."""
    return first is None or day < first + timedelta(days=TRIAL_DAYS)


def follows(first: date, day: date) -> bool:
    """True while a card's later items are logged: under 14 days after its first item."""
    return day < first + timedelta(days=FOLLOW_DAYS)


def mode_of(arm: WorkedArm, sent: WorkedSent | None) -> WorkedMode:
    """The logged mode. Only the example arm shows the card, so only it can send one."""
    return sent if arm == "example" and sent is not None else "played"


def starts_card(
    kind: str, keys: Sequence[str], met: set[str], started: set[str], rating: float | None
) -> str | None:
    """The card this item starts: its asked card, new, never started, at or under the band."""
    key = name_target(keys)
    if key is None or kind not in LINE_KINDS or key in met or key in started:
        return None
    return key if rating is None or rating <= BASIC_ABOVE[key] else None


def worked_pick(
    items: Sequence[TodayItem], met: set[str], started: set[str], rating: float | None
) -> dict[UUID, str]:
    """The first item of each card the session starts, by item id. Both arms."""
    picks: dict[UUID, str] = {}
    for item in items:
        key = starts_card(item.kind, item.concepts, met, started | set(picks.values()), rating)
        if key is not None:
            picks[item.item_id] = key
    return picks


def with_worked[S: TodaySession](session: S, user_id: UUID, picks: dict[UUID, str]) -> S:
    """A copy of the session with `worked` on each pick in the example arm."""
    items = [
        item.model_copy(update={"worked": WorkedExample(concept_key=key, idea=FOUND[key])})
        if (key := picks.get(item.item_id)) and worked_arm(user_id, key) == "example"
        else item
        for item in session.items
    ]
    return session.model_copy(update={"items": items})


def worked_props(
    arm: WorkedArm, session_id: UUID, item_id: UUID, day: date, key: str, n: int
) -> dict[str, Any]:
    """The props of one `worked_item` event. The caller adds the mode and the result."""
    return {
        "session_id": str(session_id),
        "item_id": str(item_id),
        "day": day.isoformat(),
        "arm": arm,
        "concept_key": key,
        "n": n,
    }
