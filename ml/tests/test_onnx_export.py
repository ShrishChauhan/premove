import json
from pathlib import Path

import lightgbm as lgb
import numpy as np
import numpy.typing as npt
import onnx

from premove_chess.themes import Theme
from premove_ml.onnx_export import (
    MEASURE_KEYS,
    export_booster,
    measure,
    onnx_predict,
    parity,
    rss_bytes,
    write_manifest,
)
from premove_ml.theme_lgbm import PATTERN_THEMES, THEME_SOURCES, served_tags


def _data() -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
    rng = np.random.default_rng(0)
    x = rng.integers(0, 7, size=(600, 4)).astype(np.float64)
    x[::50, 2] = np.nan  # missing values, as in the think-time categories
    return x, rng.normal(size=600)


def _binary() -> tuple[lgb.Booster, npt.NDArray[np.float64]]:
    x, _ = _data()
    y = ((x[:, 0] == 3) | (x[:, 1] > 4)).astype(np.float64)
    params = {"objective": "binary", "verbose": -1, "min_data_in_leaf": 5, "seed": 0}
    return lgb.train(params, lgb.Dataset(x, y, categorical_feature=[0]), 20), x


def _l1() -> tuple[lgb.Booster, npt.NDArray[np.float64]]:
    x, noise = _data()
    y = x[:, 1] * 0.5 + noise
    params = {"objective": "l1", "verbose": -1, "min_data_in_leaf": 5, "seed": 0}
    return lgb.train(params, lgb.Dataset(x, y, categorical_feature=[0]), 20), x


def test_binary_booster_with_a_category_matches_lightgbm(tmp_path: Path) -> None:
    booster, x = _binary()
    path = export_booster(booster, tmp_path / "b.onnx")
    got = onnx_predict(path, x)
    assert got.shape == (len(x),)
    assert np.abs(got - booster.predict(x)).max() < 1e-5


def test_l1_booster_matches_lightgbm(tmp_path: Path) -> None:
    booster, x = _l1()
    path = export_booster(booster, tmp_path / "r.onnx")
    assert np.abs(onnx_predict(path, x) - booster.predict(x)).max() < 1e-4


def test_exported_model_has_one_input_x_with_the_feature_count(tmp_path: Path) -> None:
    booster, _ = _binary()
    model = onnx.load(str(export_booster(booster, tmp_path / "b.onnx")))
    onnx.checker.check_model(model)
    assert [i.name for i in model.graph.input] == ["x"]
    dims = model.graph.input[0].type.tensor_type.shape.dim
    assert dims[1].dim_value == booster.num_feature() == 4


def test_parity_reports_no_flips_at_the_cut(tmp_path: Path) -> None:
    booster, x = _binary()
    path = export_booster(booster, tmp_path / "b.onnx")
    result = parity(booster, path, x, cut=0.5)
    assert result["rows"] == len(x)
    assert result["max_abs_diff"] < 1e-5
    assert result["flips"] == 0


def test_parity_without_a_cut_has_no_flip_count(tmp_path: Path) -> None:
    booster, x = _l1()
    result = parity(booster, export_booster(booster, tmp_path / "r.onnx"), x)
    assert "flips" not in result


def test_measure_returns_size_and_positive_times(tmp_path: Path) -> None:
    booster, x = _binary()
    path = export_booster(booster, tmp_path / "b.onnx")
    result = measure(path, x, warm_runs=2, latency_runs=3, batch_rows=100)
    assert set(result) == set(MEASURE_KEYS)
    assert result["bytes"] == path.stat().st_size
    assert result["batch_rows"] == 100
    for key in ("cold_load_s", "warm_load_s", "latency_1_ms", "batch_s"):
        assert result[key] > 0


def test_rss_bytes_is_positive() -> None:
    assert rss_bytes() > 0


def test_manifest_records_hashes_and_served_methods(tmp_path: Path) -> None:
    (tmp_path / "a.onnx").write_bytes(b"abc")
    path = write_manifest(tmp_path, {"a": {"file": "a.onnx"}}, {"extra": 1})
    manifest = json.loads(path.read_text("utf-8"))
    # sha256 of b"abc"
    assert manifest["models"]["a"]["sha256"].startswith("ba7816bf8f01cfea")
    assert manifest["theme_sources"] == THEME_SOURCES
    assert manifest["extra"] == 1


def test_served_themes_take_hanging_piece_from_the_rules() -> None:
    assert THEME_SOURCES["hangingPiece"] == "rules"
    assert THEME_SOURCES["mateIn1"] == "rules"
    lgbm_themes = [t for t in PATTERN_THEMES if t != "hangingPiece"]
    assert all(THEME_SOURCES[t] == "lightgbm" for t in lgbm_themes)
    rules: frozenset[Theme] = frozenset({"hangingPiece", "pin", "mateIn1"})
    model: frozenset[Theme] = frozenset({"fork"})
    assert served_tags(rules, model) == {"hangingPiece", "fork", "mateIn1"}


def test_served_tags_drop_a_model_hanging_piece() -> None:
    assert served_tags(frozenset(), frozenset[Theme]({"hangingPiece"})) == frozenset()
