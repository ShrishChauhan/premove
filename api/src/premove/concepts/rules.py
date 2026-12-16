"""Your rule in your words (design row D17): which card asks for a rule, and which rule to quote.

After a correct answer on a practised card, the prompt arm asks "In one line, what is the
rule?". The none arm asks nothing. The arm hangs on the user and the card. Each card is offered
once per user, in either arm, and both arms log the offer. A saved rule is quoted back as the
user's own words when the card comes up again. Never graded. Plan: `plans/d17-rule-words.md`.
"""

import hashlib
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from premove.sessions.schemas import RuleQuote, TodaySession

type RuleArm = Literal["prompt", "none"]
"""Prompt asks for the rule after a correct answer on a practised card. None does not."""

RULE_MAX = 140
"""The longest rule, in characters, after cleaning. One line on a phone."""

PROMPT_EVENT = "rule_prompt"
"""The `events` name of a card's one offer, in either arm."""

RETEST_EVENT = "rule_retest"
"""The `events` name of a later attempt on an item that shows an offered card."""


@dataclass(frozen=True)
class RuleRow:
    """The rule columns of one met card (`user_concepts`)."""

    text: str | None
    saved_at: datetime | None
    offered_at: datetime | None


def rule_arm(user_id: UUID, key: str) -> RuleArm:
    """The card's arm for this user. SHA-256 gives the same arm in every process."""
    digest = hashlib.sha256(f"d17/{user_id}/{key}".encode()).digest()
    return "prompt" if digest[0] % 2 == 0 else "none"


def clean_rule(text: str) -> str:
    """The rule as one plain line: whitespace runs become one space, control characters go.

    Raises:
        ValueError: When nothing is left, or more than `RULE_MAX` characters are.
    """
    kept = "".join(c for c in " ".join(text.split()) if unicodedata.category(c)[0] != "C")
    line = " ".join(kept.split())
    if not line:
        raise ValueError("The rule is empty.")
    if len(line) > RULE_MAX:
        raise ValueError(f"The rule is longer than {RULE_MAX} characters.")
    return line


def rule_card(keys: Sequence[str], rows: Mapping[str, RuleRow], practised: set[str]) -> str | None:
    """The item's rule card: its first card that is met and practised."""
    return next((key for key in keys if key in rows and key in practised), None)


def open_keys(rows: Mapping[str, RuleRow]) -> set[str]:
    """Met cards never offered. Only these can be offered, so no other needs the solves read."""
    return {key for key, row in rows.items() if row.offered_at is None}


def ask_card(
    keys: Sequence[str], rows: Mapping[str, RuleRow], practised: set[str], user_id: UUID
) -> str | None:
    """The card to ask a rule for after a correct answer, or None.

    The rule card, while never offered and in the prompt arm. The save side offers the same
    card, so a later key never stands in for an offered first one.
    """
    card = rule_card(keys, rows, practised)
    if card is None or rows[card].offered_at is not None or rule_arm(user_id, card) != "prompt":
        return None
    return card


def quote_of(keys: Sequence[str], rows: Mapping[str, RuleRow]) -> RuleQuote | None:
    """The first of the item's cards with a saved rule, as a quote."""
    for key in keys:
        row = rows.get(key)
        if row is not None and row.text is not None and row.saved_at is not None:
            return RuleQuote(concept_key=key, text=row.text, saved_at=row.saved_at)
    return None


def retest_card(keys: Sequence[str], rows: Mapping[str, RuleRow]) -> str | None:
    """The item's first card that was offered, so the attempt re-tests its rule."""
    return next((key for key in keys if key in rows and rows[key].offered_at is not None), None)


def with_rules[S: TodaySession](
    session: S, user_id: UUID, rows: Mapping[str, RuleRow], practised: set[str]
) -> S:
    """A copy of the session with `rule_ask` and `rule_quote` on each item."""
    items = [
        item.model_copy(
            update={
                "rule_ask": ask_card(item.concepts, rows, practised, user_id),
                "rule_quote": quote_of(item.concepts, rows),
            }
        )
        for item in session.items
    ]
    return session.model_copy(update={"items": items})


def rule_props(arm: RuleArm, session_id: UUID, item_id: UUID, key: str) -> dict[str, Any]:
    """The event props. The rule text never goes in an event."""
    return {
        "session_id": str(session_id),
        "item_id": str(item_id),
        "concept_key": key,
        "arm": arm,
    }
