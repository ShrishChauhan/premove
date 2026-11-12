"""Tests for the blunder-risk baselines, metrics and model. Synthetic data only."""

import json
import math
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from premove_ml.blunder_risk import (
    METHODS,
    NOCLOCK_COLUMNS,
    LogisticModel,
    auc,
    fit_logistic,
    load_split,
    log_loss,
    main,
    paired_bootstrap_auc,
    predict_model,
    rating_band,
    report,
    top_rate,
    train_model,
    win_band,
)
from premove_ml.features import POSITION_COLUMNS
from premove_ml.think_time import CLASSES, FEATURE_COLUMNS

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


# loader, model, report and CLI (part 2)


def synthetic_lines(n: int, seed: int) -> tuple[pa.Table, pa.Table]:
    """A lines shard and its labels. Blunders grow with a low clock and a large gap."""
    rng = np.random.default_rng(seed)
    kinds = rng.choice(CLASSES, n)
    gap = rng.uniform(0, 40, n)
    clock = rng.uniform(5, 900, n)
    elo = rng.integers(1600, 2600, n)
    logit = -3 + gap / 10 - clock / 300 - (elo - 2000) / 400
    blunder = rng.random(n) < 1 / (1 + np.exp(-logit))
    cols: dict[str, object] = {
        "game_id": [f"g{seed}-{i}" for i in range(n)],
        "ply": rng.integers(3, 120, n).astype(np.int32),
        "speed": rng.choice(["rapid", "classical"], n),
        "base_s": np.full(n, 600),
        "inc_s": rng.choice([0, 5], n),
        "mover_elo": elo,
        "opp_elo": rng.integers(1600, 2600, n),
        "clock_before_s": clock.astype(np.float32),
        "opp_clock_s": rng.uniform(5, 900, n).astype(np.float32),
        "think_s": rng.uniform(0, 30, n).astype(np.float32),
        "pieces": rng.integers(4, 32, n),
        "phase": rng.choice(["opening", "middlegame", "endgame"], n),
        "legal_moves": rng.integers(1, 50, n),
        "criticality": kinds,
        "gap": gap.astype(np.float32),
        "best_win": rng.uniform(0, 100, n).astype(np.float32),
        "prev_capture": rng.integers(0, 2, n),
    }
    for c in POSITION_COLUMNS:
        cols[c] = rng.integers(0, 10, n)
    lines = pa.table(cols)
    labels = pa.table(
        {
            "game_id": lines.column("game_id"),
            "ply": lines.column("ply"),
            "drop": pa.array(np.where(blunder, 20.0, 1.0), pa.float32()),
            "blunder": pa.array(blunder),
        }
    )
    return lines, labels


def write_data(folder: Path) -> tuple[Path, Path]:
    lines, labels = folder / "lines", folder / "labels"
    labels.mkdir(parents=True)
    for split, n, seed in (("train", 4000, 1), ("validation", 1000, 2), ("test", 1000, 3)):
        (lines / split).mkdir(parents=True)
        table, label_table = synthetic_lines(n, seed)
        pq.write_table(table, lines / split / "shard-0000.parquet")
        pq.write_table(label_table, labels / f"{split}.parquet")
    return lines, labels


def test_features_exclude_outcomes_and_lichess_evals() -> None:
    banned = {"think_s", "uci", "clock_after_s", "result", "termination"}
    for columns in (FEATURE_COLUMNS, NOCLOCK_COLUMNS):
        assert not banned & set(columns)
        assert not [c for c in columns if c.startswith("eval_")]


def test_noclock_drops_every_clock_input() -> None:
    clock = {"clock_before_s", "opp_clock_s", "base_s", "inc_s", "budget_s", "clock_share"}
    assert not clock & set(NOCLOCK_COLUMNS)
    assert set(FEATURE_COLUMNS) - set(NOCLOCK_COLUMNS) == clock


def test_load_split_raises_when_keys_differ(tmp_path: Path) -> None:
    lines, labels = write_data(tmp_path)
    data = load_split(lines, labels, "validation")
    assert len(data.y) == 1000
    table = pq.read_table(labels / "validation.parquet")
    pq.write_table(table.slice(1), labels / "validation.parquet")
    with pytest.raises(ValueError, match="labels"):
        load_split(lines, labels, "validation")


def test_rating_band_edges() -> None:
    bands = rating_band(np.array([1600, 1799, 1800, 2199, 2200, 2900]))
    assert bands.tolist() == ["1600-1799", "1600-1799", "1800-1999", "2000-2199", "2200+", "2200+"]


def test_model_beats_the_base_rate_and_is_deterministic(tmp_path: Path) -> None:
    lines, labels = write_data(tmp_path)
    train, valid = load_split(lines, labels, "train"), load_split(lines, labels, "validation")
    first = train_model(train, valid, FEATURE_COLUMNS, rounds=200, threads=1)
    second = train_model(train, valid, FEATURE_COLUMNS, rounds=200, threads=1)
    pred = predict_model(first, valid, FEATURE_COLUMNS)
    assert np.array_equal(pred, predict_model(second, valid, FEATURE_COLUMNS))
    base = np.full(len(valid.y), train.y.mean())
    assert log_loss(valid.y, pred) < log_loss(valid.y, base)


def test_report_groups_sum_to_the_split(tmp_path: Path) -> None:
    lines, labels = write_data(tmp_path)
    data = load_split(lines, labels, "test")
    rng = np.random.default_rng(0)
    out = report({"a": rng.random(1000), "rating_clock": rng.random(1000)}, data, resamples=50)
    method = out["methods"]["a"]
    for group in ("phase", "clock", "rating", "speed", "win"):
        assert sum(v["rows"] for v in method[group].values()) == 1000
        assert all("lift" in v for v in method[group].values())
    assert {"auc", "log_loss", "top10_rate", "lift"} <= set(method)
    assert "vs_rating_clock" in method
    assert "vs_rating_clock" not in out["methods"]["rating_clock"]


def test_win_band_edges_and_missing() -> None:
    bands = win_band(np.array([0, 19.9, 20, 40, 59.9, 60, 80, 100, np.nan], dtype=np.float32))
    assert bands.tolist() == [
        "0-20", "0-20", "20-40", "40-60", "40-60", "60-80", "80-100", "80-100", "missing",
    ]  # fmt: skip


def test_win_band_report_matches_a_hand_count(tmp_path: Path) -> None:
    lines, labels = write_data(tmp_path)
    data = load_split(lines, labels, "test")
    score = np.random.default_rng(1).random(1000)
    out = report({"a": score}, data, resamples=10)["methods"]["a"]["win"]
    mask = win_band(data.column("best_win")) == "40-60"
    row = out["40-60"]
    assert row["rows"] == int(mask.sum())
    assert row["rate"] == round(float(data.y[mask].mean()), 4)
    assert row["auc"] == round(auc(data.y[mask], score[mask]), 4)
    assert row["lift"] == round(top_rate(data.y[mask], score[mask])[1], 2)


def test_main_trains_scores_and_guards_test(tmp_path: Path) -> None:
    lines, labels = write_data(tmp_path)
    common = ["--lines-dir", str(lines), "--labels-dir", str(labels),
              "--model-dir", str(tmp_path / "model"), "--data-dir", str(tmp_path)]  # fmt: skip
    assert main(["train", *common, "--rounds", "50", "--no-mlflow", "--resamples", "20"]) == 0
    assert (tmp_path / "model" / "model.txt").exists()
    assert (tmp_path / "model" / "model-noclock.txt").exists()
    assert main(["score", *common, "--split", "test"]) == 2
    assert main(["score", *common, "--split", "test", "--final", "--resamples", "20"]) == 0
    saved = json.loads((tmp_path / "eval" / "blunder-risk-test.json").read_text("utf-8"))
    assert set(saved["methods"]) == set(METHODS)
    assert saved["rows"] == 1000


def test_main_exits_1_without_labels(tmp_path: Path) -> None:
    lines, _ = write_data(tmp_path)
    args = ["train", "--lines-dir", str(lines), "--labels-dir", str(tmp_path / "none")]
    assert main(args) == 1
