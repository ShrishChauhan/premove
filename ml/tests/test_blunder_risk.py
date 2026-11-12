"""Tests for the blunder-risk baselines, metrics and model. Synthetic data only."""

import math

import numpy as np
import pytest

from premove_ml.blunder_risk import (
    LogisticModel,
    auc,
    fit_logistic,
    log_loss,
    paired_bootstrap_auc,
    top_rate,
)

# logistic regression


def test_fit_logistic_recovers_known_weights() -> None:
    rng = np.random.default_rng(0)
    x = np.column_stack([rng.normal(5, 2, 20_000), rng.normal(-1, 0.5, 20_000)])
    logit = -2.0 + 0.8 * x[:, 0] - 1.5 * x[:, 1]
    y = (rng.random(20_000) < 1 / (1 + np.exp(-logit))).astype(np.float64)
    model = fit_logistic(x, y)
    weights, bias = model.coef()
    assert weights == pytest.approx([0.8, -1.5], abs=0.1)
    assert bias == pytest.approx(-2.0, abs=0.3)


def test_logistic_model_round_trips_through_json() -> None:
    rng = np.random.default_rng(1)
    x = rng.normal(0, 1, (500, 2))
    y = (x[:, 0] > 0).astype(np.float64)
    model = fit_logistic(x, y)
    again = LogisticModel.from_json(model.to_json())
    assert np.array_equal(model.predict(x), again.predict(x))
    assert np.all((model.predict(x) > 0) & (model.predict(x) < 1))


def test_fit_logistic_is_deterministic() -> None:
    rng = np.random.default_rng(2)
    x = rng.normal(0, 1, (1000, 3))
    y = (rng.random(1000) < 0.1).astype(np.float64)
    assert fit_logistic(x, y).to_json() == fit_logistic(x, y).to_json()


# metrics


def test_auc_edges_and_ties() -> None:
    y = np.array([0, 0, 1, 1])
    assert auc(y, np.array([0.1, 0.2, 0.3, 0.4])) == 1.0
    assert auc(y, np.array([0.4, 0.3, 0.2, 0.1])) == 0.0
    assert auc(y, np.full(4, 0.5)) == 0.5
    assert math.isnan(auc(np.zeros(4), np.arange(4.0)))


def test_auc_matches_a_hand_count() -> None:
    y = np.array([1, 0, 1, 0, 0, 1])
    s = np.array([0.9, 0.8, 0.5, 0.5, 0.2, 0.1])
    # Positive-negative pairs: 9. Wins: 0.9 beats 3, 0.5 beats 0.2 and ties 0.5, 0.1 beats none.
    assert auc(y, s) == pytest.approx((3 + 1 + 0.5) / 9)


def test_log_loss_matches_a_hand_value_and_stays_finite() -> None:
    y = np.array([1, 0])
    p = np.array([0.8, 0.4])
    assert log_loss(y, p) == pytest.approx(-(math.log(0.8) + math.log(0.6)) / 2)
    assert math.isfinite(log_loss(y, np.array([0.0, 1.0])))


def test_top_rate_and_lift() -> None:
    y = np.array([1] * 2 + [0] * 18)
    score = np.arange(20.0)[::-1]  # the two positives score highest
    rate, lift = top_rate(y, score, share=0.1)
    assert rate == 1.0
    assert lift == pytest.approx(10.0)


# paired bootstrap (Cowork change 2)


def test_bootstrap_of_equal_methods_is_zero() -> None:
    rng = np.random.default_rng(3)
    y = (rng.random(400) < 0.2).astype(np.int64)
    s = rng.random(400)
    diff, low, high = paired_bootstrap_auc(y, s, s, resamples=200, seed=0)
    assert (diff, low, high) == (0.0, 0.0, 0.0)


def test_bootstrap_of_perfect_against_reversed_is_one() -> None:
    y = np.array([0] * 50 + [1] * 50)
    s = np.arange(100.0)
    diff, low, high = paired_bootstrap_auc(y, s, -s, resamples=200, seed=0)
    assert (diff, low, high) == (1.0, 1.0, 1.0)


def test_bootstrap_interval_holds_the_difference_and_is_seeded() -> None:
    rng = np.random.default_rng(4)
    y = (rng.random(2000) < 0.1).astype(np.int64)
    good = y + rng.normal(0, 1, 2000)
    weak = y + rng.normal(0, 3, 2000)
    first = paired_bootstrap_auc(y, good, weak, resamples=300, seed=0)
    assert first == paired_bootstrap_auc(y, good, weak, resamples=300, seed=0)
    diff, low, high = first
    assert low < diff < high
    assert low > 0
