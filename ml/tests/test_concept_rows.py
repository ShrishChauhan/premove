"""Engine-labelled rows for the concept EBM (c11), with a fake engine."""

import json
from pathlib import Path
from typing import Any

import chess
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from premove_chess.concept_delta import INPUTS
from premove_ml import concept_rows
from premove_ml.concept_rows import build_positions, gap, run

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
TAKES = "4k3/8/8/3p4/2P1P3/8/1P6/4K3 w - - 0 1"


class FakeEngine:
    """Answers with the lowest legal move in text order, twice, as the PV."""

    def analyse(self, board: chess.Board, limit: Any, **_: Any) -> dict[str, Any]:
        first = min(board.legal_moves, key=lambda m: m.uci())
        board = board.copy()
        board.push(first)
        second = min(board.legal_moves, key=lambda m: m.uci())
        return {"pv": [first, second]}

    def quit(self) -> None:
        pass


def candidate(i: int, fen: str, uci: str, after_cp: int = -50) -> dict[str, Any]:
    return {
        "game_id": f"g{i}",
        "split": "train",
        "ply": 10,
        "fen_before": fen,
        "uci": uci,
        "mover_elo": 1500,
        "eval_before_cp": 0,
        "eval_before_mate": None,
        "eval_after_cp": after_cp,
        "eval_after_mate": None,
    }


def test_gap_is_the_movers_lost_win_chance() -> None:
    row = candidate(0, START, "e2e4", after_cp=-200)
    assert gap(row) == pytest.approx(17.6, abs=0.1)
    assert gap(row | {"eval_after_cp": None}) is None


def test_run_fills_quiet_and_other_quotas_in_order(tmp_path: Path) -> None:
    rows = [candidate(i, START, "e2e4") for i in range(3)]
    rows += [candidate(i + 3, TAKES, "c4d5") for i in range(3)]
    pq.write_table(pa.Table.from_pylist(rows), tmp_path / "c.parquet")

    manifest = run(tmp_path / "c.parquet", tmp_path, 2, 2, "abc", FakeEngine)

    counts = manifest["counts"]
    assert (counts["train_quiet"], counts["train_other"], counts["searched"]) == (2, 2, 6)
    folder = tmp_path / "concept-rows-v1-sample"
    out = pq.read_table(folder / "rows.parquet").to_pylist()
    assert [r["game_id"] for r in out if r["quiet"]] == ["g0", "g1"]
    assert {r["best"] for r in out} == {"a2a3", "b2b3"}
    assert set(INPUTS) <= set(out[0])
    assert json.loads((folder / "manifest.json").read_text("utf-8"))["quiet_rate"] == 0.5


def test_build_positions_keeps_md5_order_per_split(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(concept_rows, "HASH_KEEP", 2**32)
    monkeypatch.setattr(concept_rows, "CANDIDATES", {"test": 5, "train": 2})
    rows = [candidate(i, START, "e2e4") for i in range(4)]
    rows += [candidate(9, START, "e2e4") | {"split": "test"}]
    rows += [candidate(8, START, "e2e4") | {"ply": 2}]
    pq.write_table(pa.Table.from_pylist(rows), tmp_path / "shard-0000.parquet")

    counts = build_positions(tmp_path, tmp_path / "out")

    assert counts == {"test": 1, "train": 2}
    built = pq.read_table(tmp_path / "out" / "c11-positions.parquet").to_pylist()
    assert [r["split"] for r in built] == ["test", "train", "train"]
