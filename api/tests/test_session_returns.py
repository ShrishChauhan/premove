from datetime import UTC, date, datetime
from uuid import UUID

from premove.sessions.returns import MOVE_STEP, LastAttempt, due_returns, return_after
from premove.sessions.schemas import Confidence
from premove.sessions.types import SolvedItem

DAY = date(2026, 12, 14)
EPD = "8/8/8/8/8/1k6/8/1K6 w - -"


def last(
    n: int,
    day: int,
    *,
    hints_used: int = MOVE_STEP,
    skipped: bool = False,
    hour: int = 12,
    correct: bool = False,
    confidence: Confidence | None = None,
) -> LastAttempt:
    return LastAttempt(
        item_id=UUID(int=n),
        source="user_game",
        epd=EPD,
        solution_uci=("b1a1",),
        hints_used=hints_used,
        skipped=skipped,
        created_at=datetime(2026, 12, day, hour, tzinfo=UTC),
        correct=correct,
        confidence=confidence,
    )


def ids(items: tuple[SolvedItem, ...]) -> list[int]:
    return [item.item_id.int for item in items]


def test_a_step_3_solve_returns_3_days_later() -> None:
    (item,) = due_returns([last(1, 11)], DAY)
    assert item == SolvedItem(
        UUID(int=1), "user_game", EPD, ("b1a1",), datetime(2026, 12, 11, 12, tzinfo=UTC)
    )


def test_a_step_3_solve_waits_before_3_days() -> None:
    assert due_returns([last(1, 12, hour=0), last(2, 13), last(3, 14)], DAY) == ()


def test_a_solve_below_step_3_does_not_return() -> None:
    attempts = [last(1, 1, hints_used=steps) for steps in (0, 1, 2)]
    assert due_returns(attempts, DAY) == ()


def test_a_skip_does_not_return() -> None:
    assert due_returns([last(1, 1, skipped=True)], DAY) == ()


def test_the_oldest_attempt_comes_first_ties_by_item_id() -> None:
    attempts = [last(3, 10), last(2, 8), last(4, 8), last(1, 11)]
    assert ids(due_returns(attempts, DAY)) == [2, 4, 3, 1]


# Design row D20: confidence moves the return.


def test_a_sure_miss_returns_7_days_later() -> None:
    sure_miss = last(1, 7, hints_used=0, confidence="sure")
    assert return_after(sure_miss) == 7
    assert ids(due_returns([sure_miss], DAY)) == [1]
    assert due_returns([last(1, 8, hints_used=0, confidence="sure")], DAY) == ()


def test_a_sure_miss_at_step_3_still_waits_a_week() -> None:
    assert return_after(last(1, 7, confidence="sure")) == 7


def test_a_guessed_solve_returns_2_days_later() -> None:
    guessed = last(1, 12, hints_used=0, correct=True, confidence="guess")
    assert return_after(guessed) == 2
    assert ids(due_returns([guessed], DAY)) == [1]
    later = last(1, 13, hints_used=0, correct=True, confidence="guess")
    assert due_returns([later], DAY) == ()


def test_a_sure_solve_and_a_guessed_miss_do_not_return() -> None:
    assert return_after(last(1, 1, hints_used=0, correct=True, confidence="sure")) is None
    assert return_after(last(1, 1, hints_used=0, confidence="guess")) is None


def test_a_skipped_sure_item_does_not_return() -> None:
    assert return_after(last(1, 1, hints_used=0, skipped=True, confidence="sure")) is None


def test_the_earliest_due_day_comes_first() -> None:
    # Due on Dec 9 (sure miss on Dec 2), Dec 11 (step 3 on Dec 8), Dec 12 (guess on Dec 10).
    attempts = [
        last(3, 10, hints_used=0, correct=True, confidence="guess"),
        last(2, 8),
        last(1, 2, hints_used=0, confidence="sure"),
    ]
    assert ids(due_returns(attempts, DAY)) == [1, 2, 3]


# Design row D20b: an untouched toggle stores no confidence and keeps the normal return.


def test_an_untouched_miss_does_not_return() -> None:
    assert return_after(last(1, 1, hints_used=0)) is None


def test_an_untouched_step_3_attempt_returns_3_days_later() -> None:
    assert return_after(last(1, 1)) == 3
