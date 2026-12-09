"""Tests for the learner models (H1a). Synthetic players with known skill."""

import numpy as np

from premove_ml.blunder_risk import auc
from premove_ml.learner_models import (
    Attempts,
    calibration_error,
    elo,
    forgetting,
    rating_logits,
)


def synthetic(by_theme: bool, n: int = 600, per: int = 40, seed: int = 0) -> Attempts:
    """Players whose skill differs from their rating, overall or by theme."""
    rng = np.random.default_rng(seed)
    player = np.repeat(np.arange(n), per)
    theme = rng.integers(0, 2, n * per)
    rating = rng.normal(1500, 300, n)
    skill = rng.normal(0, 1.0, n)
    offset = rng.normal(0, 1.2, (n, 2)) if by_theme else np.zeros((n, 2))
    days = np.tile(np.linspace(0, 60, per), n) + rng.random(n * per) * 0.01
    logit = 0.8 + (rating[player] - 1500) / 400 + skill[player] + offset[player, theme]
    found = rng.random(n * per) < 1 / (1 + np.exp(-logit))
    order = np.argsort(days, kind="stable")
    return Attempts(
        player=player[order],
        theme=theme[order],
        elo=rating[player][order],
        days=days[order],
        found=found[order],
        test=days[order] >= 30,
    )


def test_calibration_error_is_zero_when_calibrated() -> None:
    rng = np.random.default_rng(1)
    p = rng.uniform(0.6, 0.95, 200_000)
    y = rng.random(len(p)) < p
    assert calibration_error(y, p) < 0.5
    assert 9 < calibration_error(y, np.clip(p + 0.1, 0, 0.99)) < 11


def test_elo_beats_rating_when_skill_differs_from_rating() -> None:
    a = synthetic(by_theme=False)
    prior = rating_logits(a, ~a.test)
    rating = 1 / (1 + np.exp(-prior))
    single = elo(a, prior, k=0.4)
    t = a.test
    assert auc(a.found[t], single[t]) > auc(a.found[t], rating[t]) + 0.03


def test_multi_concept_beats_single_when_skill_differs_by_theme() -> None:
    a = synthetic(by_theme=True)
    prior = rating_logits(a, ~a.test)
    single = elo(a, prior, k=0.4)
    multi = elo(a, prior, k=0.4, k_theme=0.4)
    t = a.test
    assert auc(a.found[t], multi[t]) > auc(a.found[t], single[t]) + 0.01


def test_forgetting_bins_count_repeats() -> None:
    a = Attempts(
        player=np.array([0, 0, 0, 1, 1]),
        theme=np.array([0, 0, 0, 0, 1]),
        elo=np.full(5, 1500.0),
        days=np.array([0.0, 0.5, 10.0, 0.0, 2.0]),
        found=np.array([True, False, True, True, True]),
        test=np.zeros(5, bool),
    )
    out = forgetting(a, {0: "fork", 1: "pin"})
    assert out["fork"]["<1"] == {"attempts": 1, "found": 0.0}
    assert out["fork"]["7-14"] == {"attempts": 1, "found": 100.0}
    assert "1-3" not in out["fork"]
    assert out["pin"] == {}
