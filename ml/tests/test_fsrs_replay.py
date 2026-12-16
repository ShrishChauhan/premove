"""Tests for the FSRS replay (H1b). Synthetic review sequences."""

import numpy as np
import pytest

from premove_chess.fsrs import DEFAULT_WEIGHTS, GOOD, first_state, retrievability
from premove_ml.fsrs_replay import interval_rates, replay, with_fit
from premove_ml.learner_models import Attempts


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
