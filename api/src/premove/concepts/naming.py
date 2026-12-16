"""Name the idea after a solve (design row D21): the arm, the asked card, look-alikes, the line.

In the name arm, a correct answer on an item with a tactics card asks "Which idea was it?"
with three chips: the asked card and two look-alikes. The coach line restates the detector
rule that tagged the item, then what each wrong chip needs. A right name is how the asked
card reaches "met". The plain arm plays as before. Plan: `plans/d21-name-idea.md`.
"""

import hashlib
from collections.abc import Sequence
from datetime import date, timedelta
from typing import Any, Literal
from uuid import UUID

from premove.sessions.schemas import NameQuiz, TodaySession

type NameArm = Literal["name", "plain"]
"""Name asks for the idea after a correct answer. Plain does not."""

SEEN_EVENT = "idea_seen"
"""The `events` name of an attempt on an item with an asked card, both arms."""

NAMED_EVENT = "idea_named"
"""The `events` name of one pick, name arm only."""

TRIAL_DAYS = 21
"""Days from the first `idea_seen` event that the user keeps an arm."""

TARGET_ORDER: tuple[str, ...] = (
    "back-rank-mate",
    "double-check",
    "skewer",
    "pin",
    "discovered-attack",
    "fork",
    "trapped-piece",
    "mate-in-2",
    "mate-in-1",
    "hanging-piece",
)
"""The tactics cards that can be asked, specific patterns before broad ones."""

LOOK_ALIKES: dict[str, tuple[str, str, str]] = {
    "mate-in-1": ("back-rank-mate", "mate-in-2", "double-check"),
    "mate-in-2": ("mate-in-1", "back-rank-mate", "double-check"),
    "back-rank-mate": ("mate-in-1", "mate-in-2", "double-check"),
    "double-check": ("discovered-attack", "fork", "pin"),
    "discovered-attack": ("double-check", "fork", "skewer"),
    "fork": ("skewer", "discovered-attack", "pin"),
    "pin": ("skewer", "discovered-attack", "trapped-piece"),
    "skewer": ("pin", "fork", "discovered-attack"),
    "hanging-piece": ("trapped-piece", "fork", "pin"),
    "trapped-piece": ("hanging-piece", "pin", "fork"),
}
"""Each card's look-alikes, closest first."""

FOUND: dict[str, str] = {
    "mate-in-1": "Your move gave checkmate.",
    "mate-in-2": "Checkmate came on your second move.",
    "back-rank-mate": "A rook or queen gave mate on the king's back rank, with its own pieces in front.",
    "double-check": "Two of your pieces gave check at once.",
    "discovered-attack": "A move uncovered a long-range piece behind it. It gave check or hit a piece you won.",
    "fork": "One of your pieces hit two targets at once, and you won one of them.",
    "pin": "An enemy piece was pinned to its king, and you won it.",
    "skewer": "A long-range piece hit a big piece. It stepped aside, and you took the piece behind.",
    "hanging-piece": "Your first move took a piece that was already loose.",
    "trapped-piece": "A quiet move left an enemy piece with no safe square, and you won it.",
}
"""What the detector found, one sentence per card. Each restates the rule in `tag_line`."""

NEEDS: dict[str, str] = {
    "mate-in-1": "Mate in one needs checkmate with one move.",
    "mate-in-2": "Mate in two needs checkmate on your second move.",
    "back-rank-mate": "A back-rank mate needs a rook or queen to mate on the king's back rank.",
    "double-check": "A double check needs two pieces to give check at once.",
    "discovered-attack": "A discovered attack needs a move that uncovers a long-range piece behind it.",
    "fork": "A fork needs one piece to hit two targets at once.",
    "pin": "A pin needs an enemy piece that cannot leave the line to its king.",
    "skewer": "A skewer needs a big piece to step aside and leave a piece behind it.",
    "hanging-piece": "A hanging piece needs a piece that was loose before your first move.",
    "trapped-piece": "A trapped piece needs an enemy piece with no safe square.",
}
"""What each card needs, one sentence per card. The line uses it for the wrong chips."""


def name_arm(user_id: UUID) -> NameArm:
    """The user's arm. SHA-256 gives the same arm in every process."""
    digest = hashlib.sha256(f"d21/{user_id}".encode()).digest()
    return "name" if digest[0] % 2 == 0 else "plain"


def in_trial(first: date | None, day: date) -> bool:
    """True with no event yet, or `day` under 21 local days after the first one."""
    return first is None or day < first + timedelta(days=TRIAL_DAYS)


def name_target(keys: Sequence[str]) -> str | None:
    """The card to ask about: the item's first card in `TARGET_ORDER`, or None."""
    return next((key for key in TARGET_ORDER if key in keys), None)


def name_choices(item_id: UUID, keys: Sequence[str]) -> list[str] | None:
    """The three chips: the asked card and two look-alikes the detector did not find.

    The tactics order fills in when look-alikes run out. The order hangs on the item, so a
    reload shows the same chips in the same places.
    """
    target = name_target(keys)
    if target is None:
        return None
    pool = [key for key in (*LOOK_ALIKES[target], *TARGET_ORDER) if key not in keys]
    wrong = list(dict.fromkeys(pool))[:2]
    return sorted(
        [target, *wrong],
        key=lambda key: hashlib.sha256(f"d21/{item_id}/{key}".encode()).digest(),
    )


def tell_apart(target: str, choices: Sequence[str]) -> str:
    """What the detector found, then what each wrong chip needs, in chip order."""
    return " ".join([FOUND[target], *(NEEDS[key] for key in choices if key != target)])


def held_back(arm: NameArm | None, keys: Sequence[str]) -> str | None:
    """The card a played attempt does not unlock: the asked card, name arm only."""
    return name_target(keys) if arm == "name" else None


def quiz_of(item_id: UUID, keys: Sequence[str]) -> NameQuiz | None:
    """The item's quiz, or None when it has no tactics card."""
    target, choices = name_target(keys), name_choices(item_id, keys)
    if target is None or choices is None:
        return None
    return NameQuiz(answer=target, choices=choices, tell=tell_apart(target, choices))


def with_names[S: TodaySession](session: S) -> S:
    """A copy of the session with `name_quiz` on each item. Name arm callers only."""
    items = [
        item.model_copy(update={"name_quiz": quiz_of(item.item_id, item.concepts)})
        for item in session.items
    ]
    return session.model_copy(update={"items": items})


def name_props(
    arm: NameArm, session_id: UUID, item_id: UUID, day: date, key: str
) -> dict[str, Any]:
    """The props both events share. Callers add the attempt or the pick."""
    return {
        "session_id": str(session_id),
        "item_id": str(item_id),
        "day": day.isoformat(),
        "arm": arm,
        "concept_key": key,
    }
