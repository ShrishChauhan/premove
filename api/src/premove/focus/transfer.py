"""Transfer proof (row G10): per-family miss rates in real games, read for the Monday recap.

A chance is an owner move in a rated game right after the opponent's mistake, in a critical
position, where the tagger finds a family on the best line. The move found it when it was
graded good. These are the H2 attempt rules (`premove_ml.implicit_attempts`), so the H2
noise floor applies (`ml/model-cards/transfer-noise.md`). One player cannot prove transfer.
The text reports direction and sample only, and never a cause. Plan:
`plans/g10-transfer-proof.md`.
"""

import hashlib
import math
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal, get_args
from uuid import UUID

import chess

from premove_chess.themes import tag_line

type Family = Literal["fork", "pin", "hangingPiece"]
"""The H2 themes. The noise floor was measured on these three only."""
FAMILIES: tuple[Family, ...] = get_args(Family.__value__)

type Verdict = Literal["too_early", "too_few", "unclear", "fewer", "more"]
"""What the recap may say about one family's change since training started."""

type Order = Literal["fixed", "ranked", "swapped"]
"""Fixed: the top leak leads clearly. Else the draw kept or swapped the two close leaks."""

WINDOW_DAYS = 28
"""Each window covers at most 4 weeks, as the H2 windows did."""
WINDOW_GAMES = 100
"""Each window reads at most this many of its newest analyzed games."""
PV_PLIES = 8
"""Best-line moves passed to the tagger, as in H2."""
VERDICT_WEEK = 3
"""No direction before the third training week."""
MIN_GAMES = 4
"""Rated games each window needs: one a week."""
MIN_CHANCES = 5
"""Chances of the family each window needs. The H2 median of 1 to 2 games a week."""
NOISE_FLOORS: tuple[tuple[int, float], ...] = ((22, 26.5), (10, 37.3), (MIN_CHANCES, 63.1))
"""The H2 95th percentile of one player's absolute change, in points, by window chances."""
CLOSE_MISSES = 1
"""Two leaks this many misses apart or closer have close scores."""

_NAMES: dict[Family, tuple[str, str]] = {
    "fork": ("forks", "fork chance"),
    "pin": ("pins", "pin chance"),
    "hangingPiece": ("free pieces", "free piece chance"),
}
_VERDICTS: dict[Verdict, str] = {
    "too_early": "The recap reads a change from your third week.",
    "too_few": "Too few chances to read a change yet.",
    "unclear": "No clear change yet.",
    "fewer": "You miss fewer of them now. One player's games show a direction, not proof.",
    "more": "You miss more of them now. One player's games show a direction, not proof.",
}


@dataclass(frozen=True, slots=True)
class Chance:
    """One owner move after an opponent mistake in a critical position.

    Attributes:
        game_id: The game.
        epd: The position before the move.
        line: The first engine line in UCI.
        found: The move was graded good.
    """

    game_id: UUID
    epd: str
    line: tuple[str, ...]
    found: bool


@dataclass(frozen=True, slots=True)
class Window:
    """The rated games read in one window and the chances in them."""

    games: int
    chances: tuple[Chance, ...] = ()


@dataclass(frozen=True, slots=True)
class Tally:
    """One family's chances in one window and how many the user found."""

    chances: int = 0
    found: int = 0

    @property
    def misses(self) -> int:
        """Chances not found."""
        return self.chances - self.found

    @property
    def miss_rate(self) -> float:
        """Misses per 100 chances. 0 without a chance."""
        return 100 * self.misses / self.chances if self.chances else 0.0


@dataclass(frozen=True, slots=True)
class FamilyRecap:
    """One family's two windows and its verdict."""

    family: Family
    before: Tally
    after: Tally
    verdict: Verdict

    @property
    def line(self) -> str:
        """The recap sentence for this family."""
        return recap_line(self)


@dataclass(frozen=True, slots=True)
class Recap:
    """The Monday recap: the training week, games per window and the families in order."""

    week: int
    games: tuple[int, int]
    order: Order
    families: tuple[FamilyRecap, ...]


def chance_families(chance: Chance) -> tuple[Family, ...]:
    """The families the tagger finds on the chance's best line, in library order."""
    try:
        found = tag_line(chess.Board(chance.epd), chance.line[:PV_PLIES])
    except ValueError:
        return ()
    return tuple(family for family in FAMILIES if family in found)


def tally(window: Window) -> dict[Family, Tally]:
    """Chances and finds per family. Families without a chance are left out."""
    counts: dict[Family, Tally] = {}
    for chance in window.chances:
        for family in chance_families(chance):
            old = counts.get(family, Tally())
            counts[family] = Tally(old.chances + 1, old.found + chance.found)
    return counts


def training_week(start: date, day: date) -> int:
    """The started training weeks on `day`: 1 for days 1 to 7 after `start`. 0 before."""
    return max(0, math.ceil((day - start).days / 7))


def noise_floor(chances: int) -> float | None:
    """The H2 noise floor for the smaller window's chances. None under `MIN_CHANCES`."""
    return next((floor for least, floor in NOISE_FLOORS if chances >= least), None)


def verdict(week: int, games: tuple[int, int], before: Tally, after: Tally) -> Verdict:
    """The lag rule, then the sample rule, then the noise rule.

    Args:
        week: The training week of the Monday.
        games: Rated games read before the start and since.
        before: The family in the 4 weeks before the start.
        after: The family since the start.
    """
    if week < VERDICT_WEEK:
        return "too_early"
    floor = noise_floor(min(before.chances, after.chances))
    if min(games) < MIN_GAMES or floor is None:
        return "too_few"
    change = after.miss_rate - before.miss_rate
    if abs(change) <= floor:
        return "unclear"
    return "fewer" if change < 0 else "more"


def order_flip(user_id: UUID, day: date) -> bool:
    """The draw between close leaks. SHA-256 gives the same draw in every process."""
    return hashlib.sha256(f"g10/{user_id}/{day.isoformat()}".encode()).digest()[0] % 2 == 1


def build_recap(week: int, before: Window, after: Window, flip: bool) -> Recap | None:
    """The recap of every family with a chance in either window. None without one.

    Leaks rank by misses since the start, then library order. When the top two are
    `CLOSE_MISSES` apart or closer, `flip` swaps them.
    """
    old, new = tally(before), tally(after)
    games = (before.games, after.games)
    rows = [
        FamilyRecap(
            family,
            old.get(family, Tally()),
            new.get(family, Tally()),
            verdict(week, games, old.get(family, Tally()), new.get(family, Tally())),
        )
        for family in FAMILIES
        if family in old or family in new
    ]
    if not rows:
        return None
    rows.sort(key=lambda row: -row.after.misses)
    order: Order = "fixed"
    if len(rows) > 1 and rows[0].after.misses - rows[1].after.misses <= CLOSE_MISSES:
        order = "swapped" if flip else "ranked"
        if flip:
            rows[0], rows[1] = rows[1], rows[0]
    return Recap(week=week, games=games, order=order, families=tuple(rows))


def recap_line(row: FamilyRecap) -> str:
    """One family's sentence: the idea, the sample in each window and the verdict."""
    plural, noun = _NAMES[row.family]
    if row.after.chances:
        since = f"you found {_count(row.after, noun)} in rated games"
    else:
        since = f"no {noun} came up in rated games"
    before = f"you found {_count(row.before)}" if row.before.chances else "none came up"
    return (
        f"One idea to watch: {plural}. Since you started, {since}. In the 4 weeks before,"
        f" {before}. {_VERDICTS[row.verdict]}"
    )


def recap_props(recap: Recap) -> dict[str, Any]:
    """The recap for the `monday_column` event. Counts are found, then chances."""
    return {
        "week": recap.week,
        "order": recap.order,
        "games": list(recap.games),
        "families": [
            {
                "family": row.family,
                "verdict": row.verdict,
                "before": [row.before.found, row.before.chances],
                "after": [row.after.found, row.after.chances],
            }
            for row in recap.families
        ],
    }


def _count(counts: Tally, noun: str | None = None) -> str:
    if noun is None:
        return f"{counts.found} of {counts.chances}"
    plural = "" if counts.chances == 1 else "s"
    return f"{counts.found} of {counts.chances} {noun}{plural}"
