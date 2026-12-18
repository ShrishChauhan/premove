"""The concept EBM's export, scorer and gate. A stand-in model replaces `interpret`."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from premove_chess.concept_delta import INPUTS
from premove_ml import concept_ebm as ce

NAMES = ("outpost_own", "see")


def fitted() -> Any:
    """One single term per input and one pair, laid out as `interpret` stores them.

    Scores carry the missing bin first and the unknown bin last, both set to 99.
    """
    pair = np.full((4, 4), 99.0)
    pair[1:-1, 1:-1] = [[0.0, 1.0], [2.0, 3.0]]
    return SimpleNamespace(
        intercept_=5.0,
        term_features_=[(0,), (1,), (0, 1)],
        term_scores_=[np.array([99, -1, 0, 4, 99.0]), np.array([99, 0, 10, 99.0]), pair],
        bins_=[[np.array([-0.5, 0.5]), np.array([0.5])], [np.array([2.0])]],
    )


def test_export_drops_the_missing_and_unknown_bins() -> None:
    out = ce.export_terms(fitted(), NAMES)
    assert out["intercept"] == 5.0
    assert out["terms"][0] == {
        "inputs": ["outpost_own"], "edges": [[-0.5, 0.5]], "scores": [-1.0, 0.0, 4.0]
    }  # fmt: skip
    # The pair reads the coarser edges of the first input and the only edges of the second.
    assert out["terms"][2]["edges"] == [[0.5], [2.0]]
    assert out["terms"][2]["scores"] == [[0.0, 1.0], [2.0, 3.0]]


def test_predict_sums_the_intercept_and_one_read_per_term() -> None:
    model = ce.export_terms(fitted(), NAMES)
    x = np.array([[-1.0, 0.0], [0.0, 2.0], [1.0, 5.0]])  # 2.0 sits on an edge: upper bin
    assert ce.term_values(model, x, NAMES).tolist() == [[-1, 0, 0], [0, 10, 1], [4, 10, 3]]
    assert ce.predict(model, x, NAMES).tolist() == [4.0, 16.0, 22.0]


def test_concept_share_counts_pairs_with_a_concept() -> None:
    model = ce.export_terms(fitted(), NAMES)
    assert ce.concept_share(model, np.array([[1.0, 5.0]]), NAMES) == pytest.approx(7 / 17)


def test_r_squared_is_one_for_a_match_and_zero_for_the_mean() -> None:
    y = np.array([0.0, 10.0, 20.0])
    assert ce.r_squared(y, y) == 1.0
    assert ce.r_squared(y, np.full(3, 10.0)) == 0.0


def test_gate_one_needs_the_margin() -> None:
    assert ce.gate_one(0.20, 0.14)["pass"]
    assert not ce.gate_one(0.20, 0.16)["pass"]


def rows_file(path: Path) -> Path:
    rng = np.random.default_rng(0)
    rows = []
    for i in range(400):
        row: dict[str, Any] = {k: float(rng.integers(-2, 3)) for k in INPUTS}
        gap = 150.0 if i == 0 else -3.0 if i == 1 else 10.0 + 4 * row["outpost_own"]
        split = "train" if i < 300 else "test"
        rows.append(row | {"split": split, "quiet": i % 2 == 0, "gap": gap})
    pq.write_table(pa.Table.from_pylist(rows), path)
    return path


def test_load_reads_one_split_and_clips_the_gap(tmp_path: Path) -> None:
    train = ce.load(rows_file(tmp_path / "rows.parquet"), "train")
    assert train["x"].shape == (300, len(INPUTS))
    assert train["y"][:2].tolist() == [100.0, 0.0]
    assert train["quiet"].sum() == 150


def test_run_stops_when_the_export_differs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fake(x: np.ndarray, y: np.ndarray, names: Any, pairs: int, workers: int) -> Any:
        model = SimpleNamespace(
            intercept_=1.0, term_features_=[(0,)], bins_=[[np.array([0.0])]],
            term_scores_=[np.array([0, 1, 2, 0.0])],
        )  # fmt: skip
        model.predict = lambda x: np.zeros(len(x))
        return model

    monkeypatch.setattr(ce, "fit_ebm", fake)
    with pytest.raises(ValueError, match="exported tables differ"):
        ce.run(rows_file(tmp_path / "rows.parquet"), tmp_path, 1, None, "abc")
