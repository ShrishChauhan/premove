"""The G9 grade and schedule rules. Pure, no database."""

from datetime import date, timedelta

import pytest

from premove.sessions.retests import (
    EXPECTED_MOVE_MS,
    MAX_DAYS,
    Card,
    expected_ms,
    grade,
    new_card,
    next_card,
)
from premove_chess.fsrs import AGAIN, EASY, GOOD, HARD, first_state, review

DAY = date(2026, 12, 17)


class TestExpectedMs:
    def test_counts_only_the_solver_moves(self) -> None:
        assert expected_ms(("e2e4",)) == EXPECTED_MOVE_MS
        assert expected_ms(("e2e4", "e7e5", "g1f3")) == 2 * EXPECTED_MOVE_MS
        assert expected_ms(("e2e4", "e7e5", "g1f3", "b8c6")) == 2 * EXPECTED_MOVE_MS

    def test_is_one_move_for_an_empty_line(self) -> None:
        assert expected_ms(()) == EXPECTED_MOVE_MS


class TestGrade:
    line = ("e2e4", "e7e5", "g1f3")  # Two solver moves: 10 s expected.

    def test_a_miss_is_again_however_fast(self) -> None:
        assert grade(False, 0, self.line) == AGAIN

    def test_within_the_expected_time_is_easy(self) -> None:
        assert grade(True, 10_000, self.line) == EASY

    def test_within_three_times_is_good(self) -> None:
        assert grade(True, 10_001, self.line) == GOOD
        assert grade(True, 30_000, self.line) == GOOD

    def test_slower_is_hard(self) -> None:
        assert grade(True, 30_001, self.line) == HARD


class TestNewCard:
    def test_starts_from_a_lapse_and_returns_next_day(self) -> None:
        card = new_card(DAY)
        assert (card.stability, card.difficulty) == first_state(AGAIN)
        assert (card.reviews, card.lapses) == (0, 0)
        assert card.reviewed_on == DAY
        assert card.due_on == DAY + timedelta(days=1)


class TestNextCard:
    card = Card(stability=6.0, difficulty=5.0, reviews=2, lapses=0, reviewed_on=DAY, due_on=DAY)

    def test_a_pass_follows_fsrs_with_whole_days(self) -> None:
        later = DAY + timedelta(days=6)
        after = next_card(self.card, GOOD, later)
        s, d = review(6.0, 5.0, 6.0, GOOD)
        assert (after.stability, after.difficulty) == pytest.approx((s, d))
        assert (after.reviews, after.lapses) == (3, 0)
        assert after.reviewed_on == later
        assert after.due_on == later + timedelta(days=round(s))

    def test_a_lapse_counts_and_comes_back_sooner(self) -> None:
        later = DAY + timedelta(days=6)
        passed = next_card(self.card, GOOD, later)
        lapsed = next_card(self.card, AGAIN, later)
        assert (lapsed.reviews, lapsed.lapses) == (3, 1)
        assert lapsed.due_on < passed.due_on

    def test_a_same_day_review_uses_zero_days(self) -> None:
        after = next_card(self.card, GOOD, DAY)
        assert after.stability == pytest.approx(review(6.0, 5.0, 0.0, GOOD)[0])
        assert after.due_on > DAY

    def test_the_due_day_is_capped(self) -> None:
        strong = Card(400.0, 1.0, 9, 0, DAY, DAY)
        after = next_card(strong, EASY, DAY + timedelta(days=400))
        assert after.due_on == after.reviewed_on + timedelta(days=MAX_DAYS)
