"""Tests for the G8 offline check: the product rule replays H1a's single-concept Elo."""

import numpy as np

from premove_ml.item_elo_check import H1, matches, replay, score
from premove_ml.learner_models import Attempts, elo, rating_logits


def synthetic(n: int = 200, per: int = 20, seed: int = 0) -> Attempts:
    """Players whose skill differs from their rating, in time order."""
    rng = np.random.default_rng(seed)
    player = np.repeat(np.arange(n), per)
    theme = rng.integers(0, 2, n * per)
    rating = rng.normal(1500, 300, n)
    skill = rng.normal(0, 1.0, n)
    days = np.tile(np.linspace(0, 60, per), n) + rng.random(n * per) * 0.01
    logit = 0.8 + (rating[player] - 1500) / 400 + skill[player]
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


def test_replay_equals_h1_single_concept_elo_row_by_row() -> None:
    a = synthetic()
    prior = rating_logits(a, ~a.test)

    np.testing.assert_allclose(replay(a, prior), elo(a, prior, k=0.2), rtol=0, atol=1e-12)


def test_score_reads_the_test_rows_only() -> None:
    a = synthetic()
    p = replay(a, rating_logits(a, ~a.test))

    row = score(a, p)

    assert set(row) == {"auc", "log_loss", "calibration_error"}
    assert 0.5 < row["auc"] < 1


def test_matches_holds_inside_the_tolerances() -> None:
    assert matches({"auc": H1["auc"] + 0.0009, "calibration_error": H1["calibration_error"] - 0.09})


def test_matches_fails_outside_the_tolerances() -> None:
    assert not matches({"auc": H1["auc"] + 0.002, "calibration_error": H1["calibration_error"]})
    assert not matches({"auc": H1["auc"], "calibration_error": H1["calibration_error"] + 0.2})
