from datetime import UTC, date, datetime
from uuid import UUID

from premove.sessions.returns import MOVE_STEP, LastAttempt, due_returns
from premove.sessions.types import SolvedItem

DAY = date(2026, 12, 14)
EPD = "8/8/8/8/8/1k6/8/1K6 w - -"


def last(
    n: int, day: int, *, hints_used: int = MOVE_STEP, skipped: bool = False, hour: int = 12
) -> LastAttempt:
    return LastAttempt(
        item_id=UUID(int=n),
        source="user_game",
        epd=EPD,
        solution_uci=("b1a1",),
        hints_used=hints_used,
        skipped=skipped,
        created_at=datetime(2026, 12, day, hour, tzinfo=UTC),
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
