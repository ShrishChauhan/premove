"""The card ladder (design row D9): met, practised, seen in your games."""

from collections.abc import Sequence
from datetime import date

from premove.concepts.ladder import CardStep, reached_steps

MON = date(2026, 12, 14)
TUE = date(2026, 12, 15)


def card_step(met: bool, solve_days: Sequence[date], moments: int) -> CardStep | None:
    """The top step, as the Collection shows it."""
    steps = reached_steps(met, solve_days, moments)
    return steps[-1] if steps else None


def test_a_locked_card_has_no_step() -> None:
    assert card_step(met=False, solve_days=[], moments=0) is None


def test_a_met_card_with_no_solves_is_met() -> None:
    assert card_step(met=True, solve_days=[], moments=0) == "met"


def test_three_solves_on_one_day_stay_met() -> None:
    assert card_step(met=True, solve_days=[MON, MON, MON], moments=0) == "met"


def test_two_solves_on_two_days_stay_met() -> None:
    assert card_step(met=True, solve_days=[MON, TUE], moments=0) == "met"


def test_three_solves_on_two_days_are_practised() -> None:
    assert card_step(met=True, solve_days=[MON, MON, TUE], moments=0) == "practised"


def test_many_solves_without_a_game_moment_stay_practised() -> None:
    days = [date(2026, 12, d) for d in range(1, 15)] * 3
    assert card_step(met=True, solve_days=days, moments=0) == "practised"


def test_one_game_moment_is_seen() -> None:
    assert card_step(met=True, solve_days=[], moments=1) == "seen"


def test_a_game_moment_without_meeting_the_card_has_no_step() -> None:
    assert card_step(met=False, solve_days=[MON, MON, TUE], moments=2) is None


def test_each_step_shows_its_own_proof() -> None:
    assert reached_steps(met=True, solve_days=[MON], moments=1) == ["met", "seen"]
    assert reached_steps(met=True, solve_days=[MON, MON, TUE], moments=1) == [
        "met",
        "practised",
        "seen",
    ]
    assert reached_steps(met=False, solve_days=[], moments=0) == []
