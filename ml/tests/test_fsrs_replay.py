"""Tests for the FSRS replay (H1b). Synthetic review sequences."""

import itertools

import numpy as np
import pytest

from premove_ml.fsrs_replay import (
    AGAIN,
    DEFAULT_WEIGHTS,
    GOOD,
    first_state,
    interval_rates,
    replay,
    retrievability,
    review,
    with_fit,
)
from premove_ml.learner_models import Attempts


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


def test_same_day_pass_keeps_stability_and_lapse_drops_it() -> None:
    s, d = 3.0, 5.0
    assert review(s, d, 0.2, GOOD)[0] >= s
    assert review(s, d, 0.2, AGAIN)[0] < s


def test_replay_marks_only_repeats_as_reviews() -> None:
    a = Attempts(
        player=np.array([0, 0, 1, 0, 0]),
        theme=np.array([0, 0, 0, 1, 0]),
        elo=np.full(5, 1500.0),
        days=np.array([0.0, 2.0, 3.0, 4.0, 40.0]),
        found=np.array([True, True, False, True, False]),
        test=np.array([False, False, False, False, True]),
    )
    r = replay(a)
    assert r.is_review.tolist() == [False, True, False, False, True]
    assert r.elapsed[1] == 2.0
    assert r.elapsed[4] == 38.0
    assert np.isnan(r.recall[0])
    s0 = first_state(GOOD)[0]
    assert r.recall[1] == pytest.approx(retrievability(2.0, s0))
    assert 0 < r.recall[4] < r.recall[1]


def test_interval_rates_fit_buckets_on_fit_rows() -> None:
    elapsed = np.array([0.5, 0.5, 2.0, 2.0, 20.0, 0.5, 20.0])
    found = np.array([True, False, True, True, False, False, True])
    fit = np.array([True, True, True, True, True, False, False])
    p = interval_rates(elapsed, found, fit)
    assert p.tolist() == [0.5, 0.5, 1.0, 1.0, 0.0, 0.5, 0.0]


def test_interval_rates_fall_back_to_overall_rate_for_empty_buckets() -> None:
    elapsed = np.array([0.5, 0.5, 10.0])
    found = np.array([True, False, True])
    fit = np.array([True, True, False])
    assert interval_rates(elapsed, found, fit)[2] == 0.5


def test_with_fit_scales_initial_stability_and_sets_decay() -> None:
    w = with_fit(2.0, 0.3)
    assert w[2] == 2 * DEFAULT_WEIGHTS[2]
    assert w[20] == 0.3
    assert w[5] == DEFAULT_WEIGHTS[5]
    assert retrievability(4.0, 4.0, w) == pytest.approx(0.9)
