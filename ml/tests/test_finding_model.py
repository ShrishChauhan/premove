"""Tests for the finding model (G5m): features, logistic fit, folds, calibration, gate."""

import chess
import numpy as np
import pytest

from premove_ml.concept_relevance import Finding
from premove_ml.finding_model import (
    FEATURES,
    features,
    fit_logistic,
    folds,
    removed_at_recall,
    slope,
    source_checks,
    verdict,
)


def test_features_reach_and_arrival() -> None:
    # White knight b1 reaches d5 in 2 (c3, d5). Black's e6 pawn guards d5, so arrival loses.
    board = chess.Board("4k3/8/4p3/8/8/8/8/1N2K3 w - - 0 1")
    row = features(board, Finding("outpost", chess.WHITE, chess.D5), use=0.5)
    assert set(FEATURES) <= set(row)
    assert (row["use"], row["used"]) == (0.5, 1.0)
    assert row["reach"] == 2
    assert row["safe_reach"] == 4
    assert row["see_arrival"] == 0
    assert (row["pieces"], row["phase"], row["center"]) == (4, 1, 1)
    assert (row["kind_outpost"], row["kind_open_file"]) == (1, 0)


def test_features_safe_file_and_hole_side() -> None:
    board = chess.Board("4k3/8/8/8/8/8/8/R3K3 w - - 0 1")
    row = features(board, Finding("open_file", chess.WHITE, 3), use=0.0)
    assert (row["reach"], row["safe_reach"], row["see_arrival"], row["used"]) == (1, 1, 1, 0.0)
    # A White hole is used by Black. Black has no knight or bishop, so no piece gets there.
    hole = features(board, Finding("hole", chess.WHITE, chess.D4), use=0.0)
    assert (hole["reach"], hole["safe_reach"], hole["see_arrival"]) == (4, 4, 0)


def test_fit_logistic_finds_the_sign_and_l2_shrinks() -> None:
    rng = np.random.default_rng(0)
    x = rng.normal(size=(400, 2))
    y = (x[:, 0] - 0.5 * x[:, 1] + rng.normal(scale=0.5, size=400) > 0).astype(float)
    w = fit_logistic(x, y, l2=0.0)
    assert w[1] > 0 > w[2]
    assert abs(fit_logistic(x, y, l2=100.0)[1]) < abs(w[1])


def test_folds_keep_positions_together() -> None:
    groups = [f"p{i // 3}" for i in range(30)]
    out = folds(groups, k=5, seed=1)
    assert sorted(set(out)) == [0, 1, 2, 3, 4]
    for g in set(groups):
        assert len({f for f, h in zip(out, groups, strict=True) if h == g}) == 1
    assert out == folds(groups, k=5, seed=1)


def test_slope_is_one_when_calibrated() -> None:
    rng = np.random.default_rng(3)
    p = rng.uniform(0.05, 0.95, size=20000)
    y = (rng.uniform(size=p.size) < p).astype(float)
    assert slope(p, y) == pytest.approx(1.0, abs=0.08)
    assert slope(0.5 + 0.5 * (p - 0.5), y) > 1.5


def test_removed_at_recall() -> None:
    pos = [0.9, 0.8, 0.7, 0.6, 0.5, 0.45, 0.4, 0.35, 0.3, 0.1]
    neg = [0.05, 0.2, 0.25, 0.32, 0.6]
    # The cut keeps 9 of 10 meaningful (0.3 and up), so 3 of 5 drop.
    assert removed_at_recall(pos, neg) == pytest.approx(0.6)


def test_source_checks_and_verdict() -> None:
    y = np.array([1, 1, 1, 1, 0, 0, 0, 0], dtype=float)
    p = np.array([0.9, 0.8, 0.75, 0.6, 0.3, 0.2, 0.15, 0.1])
    pieces = np.array([20, 10, 20, 10, 20, 10, 20, 10], dtype=float)
    base = np.full(8, 0.5)
    out = source_checks(p, y, pieces, base)
    assert out["auc"] == 1.0 and out["pieces_auc"] == 0.5
    assert out["brier"] < out["base_brier"]
    assert out["checks"]["auc"] and out["checks"]["margin"] and out["checks"]["removed"]
    checks = dict.fromkeys(("auc", "margin", "slope", "brier", "removed"), True)
    good = {"auc": 0.85, "checks": checks}
    bad = {"auc": 0.95, "checks": checks | {"slope": False}}
    assert verdict({"g5d": good, "round2": good}) == ("pass", False)
    assert verdict({"g5d": good, "round2": bad}) == ("pass", True)
    assert verdict({"g5d": bad, "round2": good}) == ("fail", False)
