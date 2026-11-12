"""Tests for the think-time heuristic, model and scoring. Synthetic shards only."""

import json
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from premove_chess import CLOCK_BUCKET_LIMITS_S
from premove_ml import think_time
from premove_ml.features import POSITION_COLUMNS
from premove_ml.think_lines import DROPPED_COLUMNS
from premove_ml.think_time import (
    CLASSES,
    EXCLUDED_COLUMNS,
    FEATURE_COLUMNS,
    clock_bucket,
    fit_heuristic,
    main,
    predict_heuristic,
    report,
    train_model,
)


def synthetic_table(n: int, seed: int) -> pa.Table:
    """Shard-shaped rows. Think time grows with the gap and the clock, plus noise."""
    rng = np.random.default_rng(seed)
    kinds = rng.choice(CLASSES, n)
    gap = np.where(kinds == "forced", np.nan, rng.uniform(0, 40, n))
    clock = rng.uniform(5, 900, n)
    think = np.clip(
        np.round(0.02 * clock * (1 + np.nan_to_num(gap) / 10) + rng.normal(0, 1, n)), 0, None
    )
    cols: dict[str, object] = {
        "game_id": [f"g{i}" for i in range(n)],
        "ply": rng.integers(3, 120, n),
        "speed": rng.choice(["rapid", "classical"], n),
        "base_s": np.full(n, 600),
        "inc_s": rng.choice([0, 5], n),
        "mover_elo": rng.integers(1600, 2600, n),
        "opp_elo": rng.integers(1600, 2600, n),
        "clock_before_s": clock.astype(np.float32),
        "opp_clock_s": rng.uniform(5, 900, n).astype(np.float32),
        "think_s": think.astype(np.float32),
        "pieces": rng.integers(4, 32, n),
        "phase": rng.choice(["opening", "middlegame", "endgame"], n),
        "legal_moves": rng.integers(1, 50, n),
        "criticality": kinds,
        "gap": gap.astype(np.float32),
        "best_win": rng.uniform(0, 100, n).astype(np.float32),
        "prev_capture": rng.integers(0, 2, n),
        "eval_before_cp": rng.integers(-300, 300, n),
    }
    for c in POSITION_COLUMNS:
        cols[c] = rng.integers(0, 10, n)
    return pa.table(cols)


def write_lines(folder: Path) -> Path:
    for split, n, seed in (("train", 3000, 1), ("validation", 800, 2), ("test", 800, 3)):
        (folder / split).mkdir(parents=True)
        pq.write_table(synthetic_table(n, seed), folder / split / "shard-0000.parquet")
    return folder


# features


def test_features_exclude_outcomes_and_lichess_evals() -> None:
    for column in (*DROPPED_COLUMNS, "think_s", "eval_before_cp", "eval_after_mate"):
        assert column in EXCLUDED_COLUMNS
        assert column not in FEATURE_COLUMNS


def test_load_split_never_reads_excluded_columns(tmp_path: Path) -> None:
    data = think_time.load_split(write_lines(tmp_path), "train")
    assert data.x.shape == (3000, len(FEATURE_COLUMNS))
    assert np.allclose(data.y, np.log1p(data.think_s))


# heuristic


def test_heuristic_multiplier_is_the_class_median() -> None:
    kinds = np.array([CLASSES.index(k) for k in ["critical"] * 3 + ["flexible"]])
    budget = np.array([10.0, 10.0, 10.0, 20.0])
    think = np.array([10.0, 20.0, 30.0, 10.0])
    mult = fit_heuristic(kinds, think, budget)
    assert mult["critical"] == pytest.approx(2.0)
    assert mult["flexible"] == pytest.approx(0.5)
    # A class with no rows falls back to the median over all rows.
    assert mult["forced"] == pytest.approx(float(np.median(think / budget)))


def test_heuristic_never_passes_the_clock() -> None:
    mult = dict.fromkeys(CLASSES, 3.0)
    kinds = np.zeros(3, dtype=np.int8)
    pred = predict_heuristic(mult, kinds, np.array([10.0, 10.0, 10.0]), np.array([5.0, 50.0, 0.0]))
    assert np.allclose(np.expm1(pred), [5.0, 30.0, 0.0])


# scoring


def test_clock_bucket_edges_match_chess_core() -> None:
    low, high = CLOCK_BUCKET_LIMITS_S
    clock = np.array([low - 0.1, low, high, high + 0.1])
    assert list(clock_bucket(clock)) == ["under-30s", "30-120s", "30-120s", "over-120s"]


def test_report_groups_sum_to_the_split(tmp_path: Path) -> None:
    data = think_time.load_split(write_lines(tmp_path), "validation")
    out = report({"constant": np.full(len(data.y), 1.5)}, data)
    method = out["methods"]["constant"]
    assert method["mae_log"] == pytest.approx(float(np.mean(np.abs(data.y - 1.5))), abs=1e-4)
    for group in ("phase", "speed", "clock"):
        assert sum(row["rows"] for row in method[group].values()) == len(data.y)
        for row in method[group].values():
            assert set(row) == {"rows", "mean_actual", "mean_pred", "mae_log", "median_abs_s"}


# model


def test_model_beats_a_constant_and_is_deterministic(tmp_path: Path) -> None:
    folder = write_lines(tmp_path)
    train, valid = (
        think_time.load_split(folder, "train"),
        think_time.load_split(folder, "validation"),
    )
    first = train_model(train, valid, rounds=200, threads=1)
    second = train_model(train, valid, rounds=200, threads=1)
    pred = think_time.predict_model(first, valid)
    assert np.array_equal(pred, think_time.predict_model(second, valid))
    constant = np.mean(np.abs(valid.y - np.median(train.y)))
    assert np.mean(np.abs(valid.y - pred)) < constant
    assert np.all(pred <= np.log1p(valid.clock_s) + 1e-6)


def test_main_trains_scores_and_guards_test(tmp_path: Path) -> None:
    folder = write_lines(tmp_path / "lines")
    common = ["--lines-dir", str(folder), "--model-dir", str(tmp_path / "model"),
              "--data-dir", str(tmp_path)]  # fmt: skip
    assert main(["train", *common, "--rounds", "50", "--no-mlflow"]) == 0
    assert (tmp_path / "model" / "model.txt").exists()
    assert main(["score", *common, "--split", "test"]) == 2
    assert main(["score", *common, "--split", "test", "--final"]) == 0
    saved = json.loads((tmp_path / "eval" / "think-time-test.json").read_text("utf-8"))
    assert set(saved["methods"]) == {"budget", "heuristic", "lightgbm"}
    assert saved["rows"] == 800
