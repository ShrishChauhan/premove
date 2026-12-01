"""LightGBM theme models on tiny synthetic feature shards. No real puzzle rows."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from premove_chess.themes import THEMES
from premove_ml.features import FEATURE_COLUMNS
from premove_ml.theme_eval import Counts
from premove_ml.theme_lgbm import (
    INPUT_COLUMNS,
    PATTERN_THEMES,
    RULE_THEMES,
    ThemeModels,
    best_threshold,
    counts_from,
    load_split,
    main,
    train,
)

ROWS = 400


def _shard(rng: np.random.Generator, split: str, n: int, start: int) -> pa.Table:
    """Random features. Each pattern label copies `own_hanging > 4`, a fixed feature rule."""
    cols: dict[str, object] = {
        "puzzle_id": [f"p{start + i:05d}" for i in range(n)],
        "split": [split] * n,
    }
    for name in FEATURE_COLUMNS:
        cols[name] = rng.integers(0, 10, n, dtype=np.int32)
    signal = np.asarray(cols["own_hanging"]) > 4
    cols["rating"] = np.where(signal, 2900, 600).astype(np.int32)  # leaks the label
    for theme in THEMES:
        cols[f"rule_{theme}"] = rng.random(n) < 0.5
    for theme in THEMES:
        cols[f"label_{theme}"] = signal if theme in PATTERN_THEMES else rng.random(n) < 0.2
    return pa.table(cols)


@pytest.fixture
def features(tmp_path: Path) -> Path:
    rng = np.random.default_rng(7)
    root = tmp_path / "theme-v1"
    start = 0
    for split, shards in (("train", 2), ("validation", 1), ("test", 1)):
        (root / split).mkdir(parents=True)
        for k in range(shards):
            pq.write_table(_shard(rng, split, ROWS, start), root / split / f"{k:03d}.parquet")
            start += ROWS
    return root


def test_input_columns_are_the_features_then_the_rule_flags() -> None:
    assert INPUT_COLUMNS == [*FEATURE_COLUMNS, *(f"rule_{t}" for t in THEMES)]
    assert len(INPUT_COLUMNS) == 63
    assert "rating" not in INPUT_COLUMNS
    assert not any(c.startswith("label_") for c in INPUT_COLUMNS)


def test_pattern_and_rule_themes_split_the_ten() -> None:
    assert set(PATTERN_THEMES) | set(RULE_THEMES) == set(THEMES)
    assert set(RULE_THEMES) == {"mateIn1", "mateIn2", "doubleCheck"}
    assert len(PATTERN_THEMES) == 7


def test_load_split_reads_float32_features_and_labels(features: Path) -> None:
    data = load_split(features, "validation")
    assert data.x.dtype == np.float32
    assert data.x.shape == (ROWS, len(INPUT_COLUMNS))
    assert set(data.labels) == set(THEMES)
    assert set(data.rules) == set(THEMES)
    table = pq.read_table(features / "validation" / "000.parquet")
    ids = table.column("puzzle_id").to_pylist()
    order = np.argsort([hashlib.md5(i.encode()).hexdigest() for i in ids])
    expected = np.asarray(table.column("own_mobility"))[order]
    assert np.array_equal(data.x[:, INPUT_COLUMNS.index("own_mobility")], expected)


def test_load_split_ignores_rating_and_label_columns(features: Path) -> None:
    data = load_split(features, "validation")
    label = data.labels["fork"].astype(np.float32)
    table = pq.read_table(features / "validation" / "000.parquet")
    rating = np.sort(np.asarray(table.column("rating"), dtype=np.float32))
    for j in range(data.x.shape[1]):
        column = data.x[:, j]
        assert not np.array_equal(column, label), INPUT_COLUMNS[j]
        assert not np.array_equal(np.sort(column), rating), INPUT_COLUMNS[j]


def test_load_split_caps_rows_by_md5_order(features: Path) -> None:
    full = load_split(features, "train")
    capped = load_split(features, "train", limit=100)
    assert capped.x.shape[0] == 100
    assert np.array_equal(capped.x, full.x[:100])


def test_best_threshold_picks_the_f1_best_cut() -> None:
    # A row is positive when prob >= cut. Three positives, two negatives (0.4 and 0.15).
    # Cut 0.15: tp 3, fp 2, F1 6/8. Cuts 0.16 to 0.30: tp 3, fp 1, F1 6/7 (best).
    # Cuts 0.31 to 0.40: tp 2, fp 1, fn 1, F1 4/6. Cuts 0.41 to 0.60: tp 2, fn 1, F1 4/5.
    probs = np.array([0.9, 0.6, 0.3, 0.4, 0.15])
    labels = np.array([True, True, True, False, False])
    threshold, f1 = best_threshold(probs, labels)
    assert threshold == pytest.approx(0.16)  # ties go to the lowest cut
    assert f1 == pytest.approx(6 / 7)


def test_best_threshold_on_a_clean_split() -> None:
    probs = np.array([0.9, 0.6, 0.3, 0.2, 0.05])
    labels = np.array([True, True, True, False, False])
    threshold, f1 = best_threshold(probs, labels)
    assert threshold == pytest.approx(0.21)
    assert f1 == pytest.approx(1.0)


def test_counts_from_arrays_reuse_counts() -> None:
    pred = np.array([True, True, False, False])
    true = np.array([True, False, True, False])
    assert counts_from(pred, true) == Counts(tp=1, fp=1, fn=1)


def _train(features: Path, out: Path) -> dict[str, object]:
    return train(features, out, train_rows=None, rounds=5, threads=1, early_stop=3)


def test_train_saves_one_model_per_pattern_theme(features: Path, tmp_path: Path) -> None:
    out = tmp_path / "models"
    info = _train(features, out)
    for theme in PATTERN_THEMES:
        assert (out / f"{theme}.txt").exists()
    for theme in RULE_THEMES:
        assert not (out / f"{theme}.txt").exists()
    saved = json.loads((out / "model.json").read_text("utf-8"))
    assert saved == info
    assert set(saved["thresholds"]) == set(PATTERN_THEMES)
    assert saved["feature_columns"] == INPUT_COLUMNS
    assert saved["lightgbm_version"]
    assert saved["train_rows"] == 2 * ROWS


def test_two_runs_give_the_same_models(features: Path, tmp_path: Path) -> None:
    first = _train(features, tmp_path / "a")
    second = _train(features, tmp_path / "b")
    assert first["thresholds"] == second["thresholds"]
    for theme in PATTERN_THEMES:
        a = (tmp_path / "a" / f"{theme}.txt").read_text("utf-8")
        b = (tmp_path / "b" / f"{theme}.txt").read_text("utf-8")
        assert a == b


def test_models_learn_the_synthetic_rule(features: Path, tmp_path: Path) -> None:
    _train(features, tmp_path / "models")
    models = ThemeModels.load(tmp_path / "models")
    data = load_split(features, "validation")
    pred = models.predict(data.x)
    assert set(pred) == set(PATTERN_THEMES)
    for theme in PATTERN_THEMES:
        assert counts_from(pred[theme], data.labels[theme]).f1 > 0.95


def test_score_refuses_the_test_split_without_final(
    features: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _train(features, tmp_path / "models")
    args = ["--features-dir", str(features), "--model-dir", str(tmp_path / "models")]
    args += ["--data-dir", str(tmp_path / "data")]
    assert main(["score", "--split", "test", *args]) == 2
    assert "--final" in capsys.readouterr().err
    assert not (tmp_path / "data" / "eval" / "theme-lgbm-test.json").exists()


def test_score_writes_a_report_with_both_methods(features: Path, tmp_path: Path) -> None:
    _train(features, tmp_path / "models")
    args = ["--features-dir", str(features), "--model-dir", str(tmp_path / "models")]
    args += ["--data-dir", str(tmp_path / "data")]
    assert main(["score", "--split", "test", "--final", *args]) == 0
    report = json.loads((tmp_path / "data" / "eval" / "theme-lgbm-test.json").read_text("utf-8"))
    assert report["split"] == "test"
    assert report["rows"] == ROWS
    for method in ("lightgbm", "rules"):
        result = report[method]
        assert set(result["themes"]) == set(THEMES)
        assert {"macro_f1_7", "macro_f1_10", "micro_f1_10"} <= set(result)
    # The 10-theme row takes the definitional themes from the rule flags in both methods.
    for theme in RULE_THEMES:
        assert report["lightgbm"]["themes"][theme] == report["rules"]["themes"][theme]
    assert report["lightgbm"]["macro_f1_7"] > 0.95
