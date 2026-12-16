"""Tests for the shared FSRS-6 rule (H1b, G9)."""

import itertools

import pytest

from premove_chess.fsrs import (
    AGAIN,
    DEFAULT_WEIGHTS,
    EASY,
    GOOD,
    HARD,
    first_state,
    interval_days,
    retrievability,
    review,
)


def test_grades_are_fsrs_numbers() -> None:
    assert (AGAIN, HARD, GOOD, EASY) == (1, 2, 3, 4)


def test_recall_is_090_at_stability_and_falls_with_time() -> None:
    s = 5.0
    assert retrievability(0.0, s) == 1.0
    assert retrievability(s, s) == pytest.approx(0.9)
    days = [0.5, 1, 3, 7, 30, 365]
    recall = [retrievability(t, s) for t in days]
    assert all(a > b for a, b in itertools.pairwise(recall))


def test_first_state_uses_grade() -> None:
    s_good, d_good = first_state(GOOD)
    s_again, d_again = first_state(AGAIN)
    assert s_good == DEFAULT_WEIGHTS[2]
    assert s_again == DEFAULT_WEIGHTS[0]
    assert d_again > d_good


def test_stability_grows_after_a_pass_and_drops_after_a_lapse() -> None:
    s, d = 10.0, 5.0
    passed = review(s, d, 10.0, GOOD)
    lapsed = review(s, d, 10.0, AGAIN)
    assert passed[0] > s
    assert lapsed[0] < s
    assert lapsed[1] > d
    assert passed[1] <= d


def test_easy_grows_stability_more_than_hard() -> None:
    s, d = 10.0, 5.0
    assert review(s, d, 10.0, EASY)[0] > review(s, d, 10.0, GOOD)[0]
    assert review(s, d, 10.0, GOOD)[0] > review(s, d, 10.0, HARD)[0]


def test_same_day_pass_keeps_stability_and_lapse_drops_it() -> None:
    s, d = 3.0, 5.0
    assert review(s, d, 0.2, GOOD)[0] >= s
    assert review(s, d, 0.2, AGAIN)[0] < s


class TestIntervalDays:
    def test_is_stability_at_90_percent_recall(self) -> None:
        assert interval_days(7.4, 30) == 7
        assert interval_days(7.6, 30) == 8

    def test_is_at_least_one_day(self) -> None:
        assert interval_days(first_state(AGAIN)[0], 30) == 1

    def test_is_capped(self) -> None:
        assert interval_days(400.0, 30) == 30
