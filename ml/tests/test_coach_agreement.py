"""Tests for the fact agreement check. A dict oracle stands in for Stockfish."""

import chess

from premove_chess import Cp, Eval
from premove_ml.coach_agreement import GATE, fact_verdicts, report

MAP = [
    ("4k3/8/8/1r3q2/8/8/4N3/4K3 w - - 0 1", "e2d4"),
    ("4k3/8/8/5r2/8/3q4/B7/R3K3 w - - 0 1", "a2b1"),
    ("4k3/8/8/8/8/2B5/8/Q3K3 w - - 0 1", "c3b2"),
    ("4k3/3q4/8/1n3b2/8/8/8/1R2K2R w - - 0 1", "h1f1"),
    ("4k3/8/4p3/3n4/8/8/8/R3K3 w - - 0 1", "a1d1"),
    ("4r1k1/8/8/8/8/8/8/2B1K3 w - - 0 1", "c1e3"),
    ("4k3/3q4/2n5/8/8/8/8/4KB2 w - - 0 1", "f1b5"),
    ("4k3/8/8/8/8/8/4N3/4R1K1 w - - 0 1", "e2c3"),
    (chess.STARTING_FEN, "g1f3"),
]


class Level:
    def analyse(self, fen: str) -> tuple[Eval, list[str]]:
        return Cp(0), []


def test_every_fixture_fact_passes_its_check() -> None:
    rows = fact_verdicts(MAP, Level(), None, Level())
    kinds = {k for k, _ in rows}
    assert {"fork", "skewer", "battery", "overloaded", "sole_defender", "blocks"} <= kinds
    assert {"pin", "discovered", "develops"} <= kinds
    assert [r for r in rows if r[1] != "correct"] == []


def test_report_holds_kinds_under_the_gate() -> None:
    rows = [("pin", "correct")] * 49 + [("pin", "incorrect")] + [("fork", "correct")] * 3
    out = report(rows)  # type: ignore[arg-type]
    assert out["pin"]["agreement"] == 0.98
    assert out["pin"]["held"] is (0.98 < GATE)
    assert out["fork"] == {
        "facts": 3,
        "correct": 3,
        "incorrect": 0,
        "unverifiable": 0,
        "agreement": 1.0,
        "held": False,
    }
    assert report([("x", "unverifiable")])["x"]["held"] is True


def test_tablebase_facts_are_checked_by_the_tablebase() -> None:
    from premove_chess.tablebase import DictTablebase

    fen = "8/2k5/8/8/1ppP2P1/4K3/8/8 w - - 0 38"
    board = chess.Board(fen)
    board.push_uci("e3d2")
    table = DictTablebase({fen: "win", board.fen(): "win"})
    rows = fact_verdicts([(fen, "e3d2")], Level(), None, Level(), table)
    assert ("eval", "correct") in rows
    assert ("result", "correct") in rows
