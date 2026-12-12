"""Tests for the fact calibration and layer ablations (G2f1)."""

import math
from pathlib import Path
from typing import Any

import pytest

from premove_chess import Cp
from premove_chess.coach_facts import DictOracle
from premove_ml import coach_eval
from premove_ml.coach_calibration import (
    ABLATIONS,
    ALPHA,
    decide,
    pair_rows,
    upper_bound,
)


def test_upper_bound_matches_known_values() -> None:
    # No error in n facts: the bound solves (1 - p) ^ n = 0.05.
    assert upper_bound(0, 150) == pytest.approx(1 - 0.05 ** (1 / 150), abs=1e-6)
    assert upper_bound(0, 150) < ALPHA < upper_bound(0, 140)
    # One error in 100: the exact one-sided 95% bound is about 4.66%.
    assert upper_bound(1, 100) == pytest.approx(0.0466, abs=5e-4)
    assert upper_bound(5, 5) == 1.0
    assert math.isnan(upper_bound(0, 0))


def test_keep_rule() -> None:
    counts = {
        "fork": (200, 0),
        "pin": (30, 0),
        "hanging": (90, 16),  # 18% observed: held on rate
        "threat": (120, 2),  # 1.7% observed: kept
        "eval": (0, 0),  # no facts: not kept, not counted
    }
    out = decide(counts)
    assert out["fork"]["kept"] and out["pin"]["kept"] and out["threat"]["kept"]
    assert out["hanging"]["rule"] == "rate" and not out["eval"]["kept"]
    assert out["_kept"]["facts"] == 350 and out["_kept"]["bound"] <= ALPHA


def test_pool_rule_holds_the_worst_kind() -> None:
    # 2.0% and 0% observed: both pass the rate rule, but the pool bound is over 2%.
    out = decide({"saves": (100, 2), "pin": (200, 0)})
    assert out["saves"]["rule"] == "pool"
    assert out["pin"]["kept"]


def test_ablations_change_the_stated_facts() -> None:
    fen = "4k3/8/8/7n/8/8/8/R5K1 w - - 0 1"
    after = "4k3/8/8/R6n/8/8/8/6K1 b - - 1 1"
    oracle = DictOracle({fen: (Cp(200), ["a1a5"]), after: (Cp(200), ["h5f4"])})
    rows = pair_rows(fen, "a1a5", oracle, None, oracle, None)
    assert set(rows) == set(ABLATIONS)
    assert any(k == "attacks" for k, _ in rows["all"]["verdicts"])
    assert not any(k == "attacks" for k, _ in rows["no_relations"]["verdicts"])
    assert rows["all"]["facts"] >= rows["no_relations"]["facts"]


def test_pairs_v3_rules(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="calibration"):
        coach_eval.load_pairs("calibration", tmp_path, "v1")
    with pytest.raises(ValueError, match="v3"):
        coach_eval.load_pairs("validation", tmp_path, "v3")
    assert coach_eval.SIZES_V3 == {"calibration": (300, 300), "test": (100, 100)}


def test_checkpoint_resumes(tmp_path: Path) -> None:
    from premove_ml.coach_calibration import resume_rows

    calls: list[str] = []

    def row(key: str) -> dict[str, Any]:
        calls.append(key)
        return {"all": {"facts": 1, "verdicts": [["eval", "correct"]], "unclear": False}}

    path = tmp_path / "rows.jsonl"
    first = resume_rows(["a", "b"], row, path)
    again = resume_rows(["a", "b", "c"], row, path)
    assert calls == ["a", "b", "c"]
    assert again[:2] == first and len(again) == 3
