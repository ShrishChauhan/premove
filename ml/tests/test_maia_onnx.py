"""Tests for the H3 parity and timing helpers. Synthetic arrays only, no torch and no model."""

import numpy as np
import pytest

from premove_ml import maia_onnx
from premove_ml.maia_onnx import compare, elo_pairs, fixture_rows, gates, latency_summary


def test_elo_pairs_cover_every_bin_in_a_fixed_order() -> None:
    pairs = elo_pairs(121)
    assert len(set(pairs)) == 121
    assert {maia_onnx.elo_bin(s) for s, _ in pairs} == set(range(11))
    assert {maia_onnx.elo_bin(o) for _, o in pairs} == set(range(11))
    assert elo_pairs(130)[121:] == pairs[:9]


def test_elo_bin_matches_maia2_bins() -> None:
    assert [maia_onnx.elo_bin(e) for e in (900, 1099, 1100, 1199, 1950, 1999, 2000, 2600)] == [
        0, 0, 1, 1, 9, 9, 10, 10
    ]  # fmt: skip


def test_masked_softmax_zeroes_illegal_moves_and_sums_to_one() -> None:
    logits = np.array([[2.0, 50.0, 1.0, 0.0]])
    legal = np.array([[True, False, True, True]])
    probs = maia_onnx.masked_softmax(logits, legal)
    assert probs[0, 1] == 0.0
    assert probs.sum() == pytest.approx(1.0)
    assert probs[0, 0] > probs[0, 2] > probs[0, 3]


def _case(n: int = 50, moves: int = 10, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    logits = rng.normal(size=(n, moves)) * 3
    legal = rng.random((n, moves)) < 0.7
    legal[:, 0] = True
    return logits, legal


def test_compare_is_perfect_on_equal_input() -> None:
    logits, legal = _case()
    value = np.zeros(len(logits))
    got = compare(logits, logits, legal, value, value)
    assert got["n"] == 50
    assert got["top1"] == 1.0 and got["top3"] == 1.0
    assert got["mean_tv"] == 0.0 and got["max_value_diff"] == 0.0
    assert got["top1_low"] < 1.0 == got["top1_high"]


def test_compare_catches_one_flipped_top_move() -> None:
    logits, legal = _case()
    other = logits.copy()
    row = other[7]
    legal_idx = np.flatnonzero(legal[7])
    best = legal_idx[np.argmax(row[legal_idx])]
    worst = legal_idx[np.argmin(row[legal_idx])]
    row[worst] = row[best] + 1.0
    value = np.zeros(len(logits))
    got = compare(logits, other, legal, value, value + 0.25)
    assert got["top1"] == pytest.approx(49 / 50)
    assert got["mean_tv"] > 0.0
    assert got["max_value_diff"] == pytest.approx(0.25)


def test_compare_ignores_illegal_moves() -> None:
    logits = np.array([[1.0, 0.0, 0.5]])
    legal = np.array([[False, True, True]])
    other = np.array([[-9.0, 0.0, 0.5]])
    value = np.zeros(1)
    got = compare(logits, other, legal, value, value)
    assert got["top1"] == 1.0 and got["top3"] == 1.0 and got["mean_tv"] == 0.0


def test_latency_summary_on_known_lists() -> None:
    got = latency_summary([float(i) for i in range(1, 101)])
    assert got == {"n": 100, "p50": 50.5, "p95": 95.05, "mean": 50.5}


def test_gates_keep_precisions_at_99_percent_and_pick_the_smallest() -> None:
    sizes = {"fp16": 40, "int8": 20, "int8-weight": 45}
    parity = {"fp16": {"top1": 0.99}, "int8": {"top1": 0.989}, "int8-weight": {"top1": 0.995}}
    got = gates({"top1": 0.9995}, parity, sizes)
    assert got == {
        "export": True, "fp16": True, "int8": False, "int8-weight": True, "smallest": "fp16"
    }  # fmt: skip
    got = gates({"top1": 0.998}, {"fp16": {"top1": 0.995}, "int8": {"top1": 0.999}}, sizes)
    assert got == {"export": False, "fp16": True, "int8": True, "smallest": "int8"}
    got = gates({"top1": 1.0}, {"fp16": {"top1": 0.5}, "int8": {"top1": 0.5}}, sizes)
    assert got["smallest"] == "fp32"


def test_fixture_rows_keep_squares_moves_and_the_top_move() -> None:
    boards = np.zeros((1, 18, 8, 8), dtype=np.float32)
    boards[0, 0, 1, 4] = 1.0  # a white pawn on e2
    boards[0, 12] = 1.0  # white to move
    legal = np.zeros((1, 5), dtype=bool)
    legal[0, [1, 3]] = True
    logits = np.array([[9.0, 1.0, 0.0, 2.0, 0.0]])
    rows = fixture_rows(["fen"], [(1500, 1250)], boards, legal, logits, ["a", "b", "c", "d", "e"])
    assert rows == [
        {
            "fen": "fen",
            "elo_self": 1500,
            "elo_oppo": 1250,
            "on": [12, *range(768, 832)],
            "legal": [1, 3],
            "top": 3,
            "top_uci": "d",
        }
    ]
