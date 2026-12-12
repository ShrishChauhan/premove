"""Eval term traces (H5): trace parsing, the material rule, deltas, rates and the run.

The trace fixtures follow the `Eval::trace` text of each Stockfish tag (`src/evaluate.cpp`).
No Stockfish binary runs here.
"""

import json
import sys
from pathlib import Path
from typing import Any

import chess
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from premove_ml import eval_traces as et

START = chess.STARTING_FEN

SF11 = """     Term    |    White    |    Black    |    Total
             |   MG    EG  |   MG    EG  |   MG    EG
 ------------+-------------+-------------+------------
    Material |  ----  ---- |  ----  ---- |  0.00  0.00
   Imbalance |  ----  ---- |  ----  ---- |  0.00  0.00
       Pawns |  0.07  0.21 |  0.07  0.21 |  0.00  0.00
     Knights | -0.08 -0.09 | -0.08 -0.09 |  0.00  0.00
     Bishops | -0.01 -0.07 | -0.01 -0.07 |  0.00  0.00
       Rooks | -0.06 -0.03 | -0.06 -0.03 |  0.00  0.00
      Queens |  0.00  0.00 |  0.00  0.00 |  0.00  0.00
    Mobility | -0.88 -1.15 | -0.53 -0.70 | -0.35 -0.45
 King safety |  1.04 -0.08 |  1.04 -0.08 |  0.00  0.00
     Threats |  0.00  0.00 |  0.00  0.00 |  0.00  0.00
      Passed |  0.00  0.00 |  0.00  0.00 |  0.00  0.00
       Space |  0.39  0.00 |  0.30  0.00 |  0.09  0.00
  Initiative |  ----  ---- |  ----  ---- |  0.00 -0.06
 ------------+-------------+-------------+------------
       Total |  ----  ---- |  ----  ---- | -0.26 -0.51

Total evaluation: -0.30 (white side)
"""

SF15 = """
info string classical evaluation enabled

 Contributing terms for the classical eval:
+------------+-------------+-------------+-------------+
|    Term    |    White    |    Black    |    Total    |
|            |   MG    EG  |   MG    EG  |   MG    EG  |
+------------+-------------+-------------+-------------+
|   Material |  ----  ---- |  ----  ---- |  0.00  0.00 |
|  Imbalance |  ----  ---- |  ----  ---- |  0.00  0.00 |
|      Pawns |  0.38 -0.07 |  0.38 -0.07 |  0.00  0.00 |
|    Knights | -0.02 -0.11 | -0.02 -0.11 |  0.00  0.00 |
|    Bishops | -0.01 -0.27 | -0.01 -0.27 |  0.00  0.00 |
|      Rooks | -0.26 -0.06 | -0.26 -0.06 |  0.00  0.00 |
|     Queens |  0.00  0.00 |  0.00  0.00 |  0.00  0.00 |
|   Mobility | -0.88 -1.15 | -0.88 -1.15 |  0.00  0.00 |
|King safety |  0.85 -0.04 |  1.25 -0.04 | -0.40  0.00 |
|    Threats |  0.00  0.00 |  0.00  0.00 |  0.00  0.00 |
|     Passed |  0.00  0.00 |  0.00  0.00 |  0.00  0.00 |
|      Space |  0.41  0.00 |  0.41  0.00 |  0.00  0.00 |
|   Winnable |  ----  ---- |  ----  ---- |  0.00 -0.10 |
+------------+-------------+-------------+-------------+
|      Total |  ----  ---- |  ----  ---- | -0.40 -0.10 |
+------------+-------------+-------------+-------------+

Classical evaluation   -0.32 (white side)
Final evaluation       -0.32 (white side)
"""


# Parsing


def test_parse_sf11_table() -> None:
    terms = et.parse_trace(SF11)
    assert terms is not None
    assert list(terms)[:3] == ["material", "imbalance", "pawns"]
    assert terms["mobility"] == et.TermRow((-88, -115), (-53, -70), (-35, -45))
    assert terms["material"].white is None and terms["material"].total == (0, 0)
    assert terms["winnable"].total == (0, -6)  # Initiative before Stockfish 12
    assert terms["total"].total == (-26, -51)
    assert len(terms) == 14


def test_parse_sf15_table() -> None:
    terms = et.parse_trace(SF15)
    assert terms is not None
    assert terms["king_safety"] == et.TermRow((85, -4), (125, -4), (-40, 0))
    assert terms["winnable"].total == (0, -10)
    assert len(terms) == 14


def test_parse_in_check_is_none() -> None:
    assert et.parse_trace("Total evaluation: none (in check)") is None
    assert et.parse_trace("\nFinal evaluation: none (in check)\n") is None


def test_parse_without_table_raises() -> None:
    with pytest.raises(ValueError):
        et.parse_trace("Unknown command: eval")


def test_lazy_trace_has_zero_mobility() -> None:
    lazy = SF15.replace("| -0.88 -1.15 | -0.88 -1.15 |", "|  0.00  0.00 |  0.00  0.00 |")
    assert et.is_lazy(et.parse_trace(lazy) or {})
    assert not et.is_lazy(et.parse_trace(SF15) or {})


# Phase, blend and deltas


def test_phase_and_blend() -> None:
    assert et.phase(chess.Board()) == 1.0
    assert et.phase(chess.Board("4k3/8/8/8/8/8/8/4K3 w - - 0 1")) == 0.0
    assert et.phase(chess.Board("4k3/8/8/8/8/8/8/R3K3 w - - 0 1")) == pytest.approx(5 / 62)
    assert et.blend((100, -50), 1.0) == 100
    assert et.blend((100, -50), 0.5) == 25


def _terms(king: tuple[int, int], mobility: tuple[int, int]) -> dict[str, et.TermRow]:
    return {
        "king_safety": et.TermRow(None, None, king),
        "mobility": et.TermRow(None, None, mobility),
    }


def test_deltas_take_the_movers_view() -> None:
    before = _terms((0, 0), (40, 40))
    after = _terms((-60, 0), (40, 40))
    assert et.deltas(before, after, 1.0, chess.WHITE) == {"king_safety": -60, "mobility": 0}
    assert et.deltas(before, after, 1.0, chess.BLACK) == {"king_safety": 60, "mobility": 0}
    assert et.deltas(before, after, 0.0, chess.WHITE) == {"king_safety": 0, "mobility": 0}


# The material rule


def test_material_counts_from_the_movers_view() -> None:
    board = chess.Board("4k3/8/8/8/8/8/8/R3K3 w - - 0 1")
    assert et.material(board, chess.WHITE) == 5
    assert et.material(board, chess.BLACK) == -5


def test_short_line_extends_through_captures() -> None:
    # 1. e4 d5 2. exd5 Qxd5 3. Nc3 Qa5: 6 plies, ends quiet.
    line = ["e2e4", "d7d5", "e4d5", "d8d5", "b1c3", "d5a5"]
    end = et.short_line_end(chess.Board(), line, plies=3)
    assert len(end.move_stack) == 4  # e4d5 is ply 3, d8d5 recaptures
    assert len(et.short_line_end(chess.Board(), line, plies=6).move_stack) == 6
    assert len(et.short_line_end(chess.Board(), line[:2], plies=6).move_stack) == 2


def test_quiet_lines_are_positional() -> None:
    assert et.is_positional(START, ["e2e4", "e7e5"], ["d2d4", "d7d5"])


def test_an_even_trade_is_positional() -> None:
    trade = ["e2e4", "d7d5", "e4d5", "d8d5"]
    assert et.is_positional(START, trade, ["d2d4", "d7d5"])


def test_a_line_that_wins_material_is_not_positional() -> None:
    fen = "4k3/8/8/3q4/8/8/8/3RK3 w - - 0 1"  # Rxd5 wins the queen
    assert not et.is_positional(fen, ["d1d5", "e8e7"], ["e1e2", "e8e7"])
    assert not et.is_positional(fen, ["e1e2", "e8e7"], ["d1d5", "e8e7"])


# Rates and the gate


def _row(group: str, band: str, delta: dict[str, int], version: str = "sf15") -> dict[str, Any]:
    traces = {version: {"delta": delta, "gap": {k: v // 2 for k, v in delta.items()}}}
    return {"group": group, "band": band, "traces": traces}


def test_term_rates_count_against_and_moved() -> None:
    rows = [
        _row("positional", "1200", {"mobility": -30, "space": 30}),
        _row("positional", "1200", {"mobility": -10, "space": -25}),
        _row("control", "1200", {"mobility": -60, "space": 0}),
        _row("control", "1200", {"mobility": 0, "space": 0}),
        {"group": "positional", "band": "1200", "traces": {"sf15": None}},
    ]
    rates = et.term_rates(rows, "sf15")
    cell = rates["positional"]["1200"]
    assert cell["n"] == 2
    assert cell["terms"]["mobility"] == {
        "against": 0.5, "moved": 0.5, "mean_delta": -20.0, "gap_against": 0.0, "mean_gap": -10.0
    }  # fmt: skip
    assert cell["terms"]["space"]["against"] == 0.5
    assert cell["terms"]["space"]["moved"] == 1.0
    assert rates["control"]["1200"]["terms"]["mobility"]["gap_against"] == 0.5
    assert et.lift(rates)["1200"]["mobility"] == 0.0
    assert et.lift(rates)["1200"]["space"] is None


def test_term_rates_skip_rows_without_a_gap() -> None:
    row = _row("positional", "1200", {"mobility": -60})
    row["traces"]["sf15"]["gap"] = None
    rows = [row, _row("positional", "1200", {"mobility": -60})]
    terms = et.term_rates(rows, "sf15")["positional"]["1200"]["terms"]
    assert terms["mobility"]["against"] == 1.0
    assert terms["mobility"]["gap_against"] == 1.0
    assert terms["mobility"]["mean_gap"] == -30.0


def test_gate_needs_three_terms_in_every_band() -> None:
    def cell(against: dict[str, float]) -> dict[str, Any]:
        return {"n": 10, "terms": {t: {"gap_against": a} for t, a in against.items()}}

    three = {"mobility": 0.2, "space": 0.1, "king_safety": 0.3, "material": 0.9}
    two = {"mobility": 0.2, "space": 0.09, "king_safety": 0.3, "imbalance": 0.5}
    passed = et.gate({"positional": {"1200": cell(three), "1600": cell(three)}})
    assert passed["pass"]
    assert passed["bands"]["1200"] == ["king_safety", "mobility", "space"]
    failed = et.gate({"positional": {"1200": cell(three), "1600": cell(two)}})
    assert not failed["pass"]


# Concept detectors (G5a)


def test_weak_pawns_and_passed_edge() -> None:
    board = chess.Board("4k3/p7/8/8/8/8/P1P4P/4K3 w - - 0 1")
    assert et.weak_pawns(board, chess.WHITE) == 3  # a2, c2 and h2 are isolated
    assert et.passed_edge(board, chess.WHITE) == 2  # c2 and h2 against none
    assert et.passed_edge(board, chess.BLACK) == -2


def test_detector_check_splits_on_the_detector() -> None:
    rows = [
        _row("positional", "1200", {"pawns": -30, "passed": 0}) | {"d_weak": 1, "d_passed": 0},
        _row("positional", "1200", {"pawns": 0, "passed": -40}) | {"d_weak": 0, "d_passed": -1},
        _row("positional", "1200", {"pawns": 0, "passed": 0}) | {"d_weak": 0, "d_passed": 0},
    ]
    check = et.detector_check(rows, "sf15")
    assert check["pawns"] == {"n_with": 1, "with": 1.0, "n_without": 2, "without": 0.0}
    assert check["passed"] == {"n_with": 1, "with": 1.0, "n_without": 2, "without": 0.0}


# The trace engine process


def test_trace_engine_talks_to_a_uci_process(tmp_path: Path) -> None:
    script = tmp_path / "fake_engine.py"
    script.write_text(
        "import sys\n"
        f"TRACE = {SF15!r}\n"
        "nnue = 'on'\n"
        "for line in sys.stdin:\n"
        "    cmd = line.strip()\n"
        "    if cmd == 'uci':\n"
        "        print('id name Fake 15')\n"
        "        print('option name Use NNUE type check default true')\n"
        "        print('uciok')\n"
        "    elif cmd == 'setoption name Use NNUE value false':\n"
        "        nnue = 'off'\n"
        "    elif cmd == 'isready':\n"
        "        print('readyok')\n"
        "    elif cmd == 'eval':\n"
        "        print(TRACE.replace('classical evaluation', 'nnue ' + nnue))\n"
        "    elif cmd == 'quit':\n"
        "        break\n"
        "    sys.stdout.flush()\n",
        encoding="utf-8",
        newline="\n",
    )
    engine = et.TraceEngine([sys.executable, str(script)])
    try:
        assert engine.name == "Fake 15"
        text = engine.trace(START)
        assert "nnue off" in text
        assert et.parse_trace(text) == et.parse_trace(SF15)
    finally:
        engine.quit()


# The run


class FakeSearch:
    """Answers `analyse` with the lowest legal move in text order, twice, as the PV."""

    def analyse(self, board: chess.Board, limit: Any, **_: Any) -> dict[str, Any]:
        first = min(board.legal_moves, key=lambda m: m.uci())
        board = board.copy()
        board.push(first)
        second = min(board.legal_moves, key=lambda m: m.uci())
        return {"pv": [first, second]}

    def quit(self) -> None:
        pass


class FakeTrace:
    """Mobility rises with White's legal moves. Other terms stay zero."""

    name = "Fake"

    def trace(self, fen: str) -> str:
        board = chess.Board(fen)
        board.turn = chess.WHITE
        mob = board.legal_moves.count() / 100
        cell = f"{mob:5.2f} {mob:5.2f}"
        return SF15.replace(
            "| -0.88 -1.15 | -0.88 -1.15 |  0.00  0.00 |", f"| {cell} |  0.00  0.00 | {cell} |"
        )

    def quit(self) -> None:
        pass


def _positions(path: Path) -> Path:
    rows: list[dict[str, Any]] = []
    for band in ("1200", "1600"):
        for kind, played in (("mistake", "g1h3"), ("mistake", "f2f3"), ("control", "e2e4")):
            rows.append(
                {"game_id": f"g{len(rows)}", "ply": 10, "fen": START, "played": played,
                 "mover_elo": int(band) + 50, "band": band, "kind": kind, "drop": 12.0}
            )  # fmt: skip
    pq.write_table(pa.Table.from_pylist(rows), path)
    return path


def test_run_writes_report_rows_and_manifest(tmp_path: Path) -> None:
    positions = _positions(tmp_path / et.POSITIONS_FILE)
    out = tmp_path / "out"
    factories = {"sf11": FakeTrace, "sf15": FakeTrace}
    report = et.run(positions, out, 1, None, "c0ffee", FakeSearch, factories, 1000, {})
    folder = out / "eval-traces-v1"
    assert report["counts"]["rows"] == 6
    assert report["counts"]["groups"] == {"control": 2, "positional": 4}
    pos = report["versions"]["sf15"]["rates"]["positional"]["1200"]
    assert pos["n"] == 2
    assert pos["terms"]["mobility"]["mean_delta"] < 0  # f2f3 takes a White move away
    assert set(report["versions"]) == {"sf11", "sf15"}
    assert "gate" in report["versions"]["sf15"]
    manifest = json.loads((folder / "manifest.json").read_text("utf-8"))
    assert manifest["commit"] == "c0ffee"
    table = pq.read_table(folder / "rows.parquet")
    assert table.num_rows == 6
    assert "sf15_mobility_d" in table.column_names
    assert "game_id" in table.column_names and "mover_id" not in table.column_names


def test_run_limit_keeps_n_per_kind_and_band(tmp_path: Path) -> None:
    positions = _positions(tmp_path / et.POSITIONS_FILE)
    out = tmp_path / "out"
    report = et.run(positions, out, 1, 1, "c0ffee", FakeSearch, {"sf15": FakeTrace}, 1000, {})
    assert report["counts"]["rows"] == 4
    assert (out / "eval-traces-v1-sample" / "report.json").exists()


def test_main_needs_a_build_dir(capsys: pytest.CaptureFixture[str]) -> None:
    assert et.main(["--engine", sys.executable]) == 1
    assert "--build-dir" in capsys.readouterr().err
