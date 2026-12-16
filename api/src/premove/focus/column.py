"""The Monday column (design row D25): last week's best certified move, on Monday only.

The candidates are certified moments (`focus.receipt.moment`) in the owner's rated games
of the local week before the Monday. Only held moments head a column. Each is graded good
by the engine and certified by the board detector. The best one kept the most valuable
piece safe. A free piece taken with the move breaks a tie, then the newest game, then the
earlier ply. Every sentence fills a fixed template with certified values. No LLM. Plan:
`plans/d25-monday-column.md`.
"""

import hashlib
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

import chess

from premove.focus.receipt import Moment
from premove.focus.templates import receipt_text
from premove_chess.relations import VALUES

type ColumnArm = Literal["column", "plain"]
"""The column arm sees the column. The plain arm sees nothing inside the trial."""

type ColumnKind = Literal["headline", "quiet"]
"""A headline from last week, or one earlier held moment for a week without one."""

COLUMN_EVENT = "monday_column"
"""The `events` name of the first column call of a local Monday, both arms."""

TRIAL_DAYS = 28
"""Days from the first `monday_column` event that the user keeps an arm: four Mondays."""

COLUMN_GAMES = 20
"""The column reads at most this many of the newest games of the week or before it."""

CUE_WATCH = "One idea to watch: when they move, ask what it attacks."
"""The watch line of a week with no loose piece: the D2 focus cue."""


@dataclass(frozen=True, slots=True)
class Column:
    """One column.

    Attributes:
        kind: Headline or quiet.
        moment: The held moment the column shows.
        title: The heading.
        paragraph: The receipt sentence, and the week sample under a headline.
        watch: The idea to watch.
        games: Rated games read in the week.
        came_up: Moments in those games.
        held: Held moments among them.
    """

    kind: ColumnKind
    moment: Moment
    title: str
    paragraph: str
    watch: str
    games: int
    came_up: int
    held: int


def week_bounds(day: date, timezone: str) -> tuple[datetime, datetime] | None:
    """Local midnight of last Monday and of `day`. None unless `day` is a Monday."""
    if day.weekday() != 0:
        return None
    zone = ZoneInfo(timezone)
    start = datetime.combine(day - timedelta(days=7), time(), tzinfo=zone)
    return start, datetime.combine(day, time(), tzinfo=zone)


def headline(week: Sequence[Moment]) -> Moment | None:
    """The best held moment. The moments go newest game first, in ply order."""
    held = [found for found in week if found.outcome == "held"]
    # max keeps the first of equal keys: the newest game, then the earlier ply.
    return max(held, key=lambda found: (_value(found.piece), _value(found.took)), default=None)


def watch_text(week: Sequence[Moment]) -> str:
    """The piece kind left loose most often last week, else the focus cue."""
    loose = [found.piece for found in week if found.outcome == "missed"]
    if not loose:
        return CUE_WATCH
    counts = Counter(loose)
    # Ties go to the more valuable kind, then to the first one in the week.
    piece = max(counts, key=lambda kind: (counts[kind], _value(kind)))
    n, total = counts[piece], len(loose)
    start = f"One idea to watch: your {piece}s."
    if total == 1:
        return f"{start} Last week's one loose piece was a {piece}."
    if n == total:
        return f"{start} All {total} loose pieces last week were {piece}s."
    were = f"was a {piece}" if n == 1 else f"were {piece}s"
    return f"{start} {n} of last week's {total} loose pieces {were}."


def build_column(week: Sequence[Moment], games: int, earlier: Moment | None) -> Column | None:
    """The column from last week's moments in `games` rated games.

    Without a held moment in the week, the column shows `earlier`, the newest held moment
    before it. None when neither exists.
    """
    came_up = len(week)
    held = sum(found.outcome == "held" for found in week)
    best = headline(week)
    if best is not None:
        times = "once" if came_up == 1 else f"{came_up} times"
        noun = "game" if games == 1 else "games"
        kept = "You held it." if came_up == 1 else f"You held {held} of them."
        sample = (
            f"Across {games} rated {noun} last week, a piece of yours was under attack or left"
            f" loose {times}. {kept}"
        )
        return Column(
            kind="headline",
            moment=best,
            title="Your move of the week",
            paragraph=f"{receipt_text(best)} {sample}",
            watch=watch_text(week),
            games=games,
            came_up=came_up,
            held=held,
        )
    if earlier is None:
        return None
    return Column(
        kind="quiet",
        moment=earlier,
        title="One you held",
        paragraph=receipt_text(earlier),
        watch=watch_text(week),
        games=games,
        came_up=came_up,
        held=held,
    )


def column_arm(user_id: UUID) -> ColumnArm:
    """The user's arm. SHA-256 gives the same arm in every process."""
    digest = hashlib.sha256(f"d25/{user_id}".encode()).digest()
    return "column" if digest[0] % 2 == 0 else "plain"


def in_trial(first: date | None, day: date) -> bool:
    """True with no event yet, or `day` under 28 local days after the first one."""
    return first is None or day < first + timedelta(days=TRIAL_DAYS)


def column_shown(arm: ColumnArm, first: date | None, day: date) -> bool:
    """Whether Today shows the column. After the trial both arms see it."""
    return arm == "column" or not in_trial(first, day)


def _value(piece: str | None) -> int:
    return 0 if piece is None else VALUES[chess.PIECE_NAMES.index(piece)]
