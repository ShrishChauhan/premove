import json
from pathlib import Path
from typing import Any

import chess
import chess.engine

from premove_ml import plan_views
from premove_ml.plan_views import build_rows, in_pool, run, view

START = chess.STARTING_FEN


def _accounts(pool: bool, n: int) -> list[str]:
    return [a for a in (f"author{i}" for i in range(200)) if in_pool(a) == pool][:n]


class FakeEngine:
    """Answers every search with the first legal moves, scored 10 for the side to move."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, int]] = []

    def analyse(self, board: chess.Board, limit: Any, multipv: int, game: object) -> list[Any]:
        self.calls.append((board.fen(), multipv))
        moves = list(board.legal_moves)[:multipv]
        score = chess.engine.PovScore(chess.engine.Cp(10), board.turn)
        return [{"score": score, "pv": [m]} for m in moves]


def test_pool_split_is_the_c21_hash() -> None:
    # sha256("lock:" + account) even = pool, odd = locked (c21, fixed 2026-12-21)
    pool, locked = _accounts(True, 5), _accounts(False, 5)
    assert all(in_pool(a) for a in pool) and not any(in_pool(a) for a in locked)


def test_build_rows_never_keeps_locked_authors() -> None:
    pool, locked = _accounts(True, 3), _accounts(False, 3)
    rows = [{"account": a, "fen": START, "move": "e2e4", "steps": ["g1f3", "f1c4"]} for a in pool]
    rows += [{"account": a, "fen": START, "move": "e2e4", "steps": ["d2d4"]} for a in locked]
    rows += [{"account": a, "fen": START, "move": "d2d4"} for a in pool + locked]
    rows += [{"account": pool[0], "fen": START, "move": "c2c4", "idea": ["c4c5"]}]
    got = build_rows(rows, others=10)
    assert {r["account"] for r in got} <= set(pool)
    assert sum(bool(r["steps"]) for r in got) == 3
    # an idea label without steps is neither a named move nor an unlabelled other
    assert all(r["move"] != "c2c4" for r in got)
    assert len(got) == 6


def test_build_rows_is_fixed_by_the_seed() -> None:
    pool = _accounts(True, 4)
    rows = [{"account": a, "fen": START, "move": m} for a in pool for m in ("e2e4", "d2d4")]
    assert build_rows(rows, others=3) == build_rows(rows, others=3)


def test_view_follows_the_mover_while_the_opponent_passes() -> None:
    engine = FakeEngine()
    row = {"account": "a", "fen": START, "move": "e2e4", "steps": ["g1f3"], "idea": []}
    got = view(engine, row, nodes=100)  # type: ignore[arg-type]
    assert len(got["replies"]) == 4 and len(got["pass"]) == 3 and len(got["before"]) == 3
    assert len(got["alone"]) == plan_views.PASSES
    assert got["replies"][0][0] == 10
    # the first pass position has White to move again
    assert chess.Board(engine.calls[1][0]).turn == chess.WHITE


def test_view_skips_an_illegal_move() -> None:
    row = {"account": "a", "fen": START, "move": "e2e5", "steps": [], "idea": []}
    assert view(FakeEngine(), row, nodes=100)["skip"] == 1  # type: ignore[arg-type]


def test_run_writes_views_and_manifest(tmp_path: Path) -> None:
    rows = [
        {"account": "a", "fen": START, "move": "e2e4", "steps": ["g1f3", "f1c4"], "idea": []},
        {"account": "b", "fen": START, "move": "d2d4", "steps": [], "idea": []},
    ]
    engine = FakeEngine()
    meta = {"commit": "c0ffee", "engine": "fake", "seed": 17}
    manifest = run(rows, tmp_path, 1, "", 100, meta, one=lambda r: view(engine, r, 100))  # type: ignore[arg-type]
    lines = (tmp_path / "views.jsonl").read_text().splitlines()
    assert [json.loads(x)["move"] for x in lines] == ["e2e4", "d2d4"]
    assert manifest["named"] == 1 and manifest["chains"] == 1 and manifest["others"] == 1
    assert json.loads((tmp_path / "manifest.json").read_text())["engine"] == "fake"
