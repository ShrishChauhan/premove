"""The daily reminder of design row D7: the random hold and the message.

At the cue the reminder goes out with probability `SEND_SHARE` and is held otherwise. The
draw is seeded by the user and the local day, so every device and every redelivered job
of that day gets the same arm. Both arms are logged in `cue_reminders`.

When a game played in the `FRESH` hours before the cue holds a receipt moment (design row
D2), the reminder names it as an offer. The copy never names a loss. Plan:
`plans/d7-cue-reminders.md`.
"""

import hashlib
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal
from uuid import UUID

from premove.focus.receipt import Receipt

type Arm = Literal["send", "hold"]
type Kind = Literal["plain", "held", "missed"]

SEND_SHARE = 0.7
"""The share of user-days that get the reminder."""

FRESH = timedelta(hours=48)
"""A game played this long before the cue, or less, is fresh."""

OFFER = "Want to look at it?"

MOMENT_URL = "/"
"""The home page, where the receipt card shows the moment."""


@dataclass(frozen=True, slots=True)
class Message:
    """One reminder text.

    Attributes:
        kind: `plain`, or the receipt outcome the text names.
        body: The notification text.
        url: The page the notification opens. The home page shows the receipt card.
    """

    kind: Kind
    body: str
    url: str


PLAIN = Message("plain", "Today's session is ready", "/session")


def cue_arm(user_id: UUID, day: date) -> Arm:
    """Draw the arm of one user-day: `send` with probability `SEND_SHARE`, else `hold`.

    The first 8 bytes of SHA-256 of `d7/<user id>/<day>` give a fraction in [0, 1).
    """
    digest = hashlib.sha256(f"d7/{user_id}/{day.isoformat()}".encode()).digest()
    return "send" if int.from_bytes(digest[:8]) / 2**64 < SEND_SHARE else "hold"


def reminder_message(receipt: Receipt | None, cue_at: datetime) -> Message:
    """The receipt's moment when its game is fresh at the cue, else the plain reminder."""
    if receipt is None or receipt.shown.move.played_at < cue_at - FRESH:
        return PLAIN
    shown = receipt.shown
    start = f"Move {shown.move_number} of a recent game"
    piece = f"your {shown.piece} on {shown.square}"
    if shown.outcome == "held":
        return Message(
            "held", f"{start}: {piece} was under attack and you kept it safe. {OFFER}", MOMENT_URL
        )
    return Message("missed", f"{start} has a moment with {piece}. {OFFER}", MOMENT_URL)
