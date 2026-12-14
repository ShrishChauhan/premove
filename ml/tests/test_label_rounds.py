"""Tests for Claude label rounds: the rule check, the meaning pass, the sampler and kappa."""

from collections import Counter

import chess
import pytest

from premove_ml.label_rounds import (
    gate,
    kappa,
    label,
    rule_findings,
    sample,
)
from premove_ml.sts_agreement import findings

CARLSBAD = "r1bq1rk1/pp2bppp/2p2n2/3p4/3P4/2NBPN2/PP3PPP/R2QK2R w KQ - 0 1"
MIDDLEGAMES = [
    chess.STARTING_FEN,
    CARLSBAD,
    "r1bq1rk1/pp1n1pbp/5np1/3p4/PP1Pp3/4P1P1/3N1PBP/RNBQ1RK1 w - - 1 12",
    "rnq2rk1/2pbb1pp/p2p2n1/1P1Pp3/4Pp2/1BNQ1N2/1PPB1PPP/R4RK1 w - - 1 14",
    "2r2rk1/1b2qppp/p3pn2/1p6/3N4/1B2P3/PP2QPPP/2RR2K1 b - - 0 18",
    "5r1k/5B1p/1p1r4/p3b2R/P1p4P/4P3/6PK/5R2 w - - 2 31",
    "3r2k1/pp3ppp/2n5/2Np4/3P4/6P1/PP3P1P/2R3K1 w - - 0 25",
]


@pytest.mark.parametrize("fen", MIDDLEGAMES)
def test_the_rule_check_finds_what_the_detectors_find(fen: str) -> None:
    assert rule_findings(chess.Board(fen)) == set(findings(chess.Board(fen)))


def test_the_rule_check_names_a_carlsbad_and_an_open_diagonal() -> None:
    found = rule_findings(chess.Board(CARLSBAD))
    assert ("structure", "White structure: carlsbad") in found
    board = chess.Board("6k1/5ppp/8/8/8/8/1B3PPP/6K1 w - - 0 1")
    assert ("diagonal", "White bishop b2 on open diagonal a1-h8") in rule_findings(board)


def test_the_rule_check_names_a_knight_route_and_a_lever() -> None:
    board = chess.Board("4k3/8/8/3p4/4P3/8/8/1N2K3 w - - 0 1")
    found = rule_findings(board)
    assert ("lever", "Black lever d5-d4") not in found
    board = chess.Board("4k3/8/8/8/4P3/8/8/1N2K3 w - - 0 1")
    assert ("route", "White knight route b1-c3 to outpost d5") in rule_findings(board)
    board = chess.Board("4k3/8/8/3p4/8/4P3/8/4K3 w - - 0 1")
    assert ("lever", "White lever e3-e4") in rule_findings(board)
    assert ("lever", "Black lever d5-d4") in rule_findings(board)


@pytest.mark.parametrize(
    "fen",
    [
        "4k3/8/8/8/4P3/8/8/1N2K3 w - - 0 1",
        "4k3/8/8/3p4/8/2P1P3/1N6/4K3 w - - 0 1",
        "r1bq1rk1/pp3ppp/2n1pn2/3p4/2PP4/2N2N2/PP3PPP/R2QKB1R w KQ - 0 9",
    ],
)
def test_the_rule_check_agrees_on_routes_and_levers(fen: str) -> None:
    assert rule_findings(chess.Board(fen)) == set(findings(chess.Board(fen)))


ENDGAMES = [
    "8/8/8/2p5/8/8/8/K6k w - - 0 1",
    "8/5pk1/6p1/3K4/8/6P1/5P2/8 w - - 0 1",
    "8/p4k2/1p6/2p1K3/2P5/1P6/P7/8 w - - 0 1",
    "2r3k1/5pp1/4p2p/3pP3/3P4/5N2/5PPP/2R3K1 b - - 0 30",
]


@pytest.mark.parametrize("fen", ENDGAMES)
def test_the_rule_check_agrees_on_king_routes(fen: str) -> None:
    assert rule_findings(chess.Board(fen)) == set(findings(chess.Board(fen)))


def test_the_rule_check_names_a_king_route_only_with_queens_off() -> None:
    found = rule_findings(chess.Board("8/8/8/2p5/8/8/8/K6k w - - 0 1"))
    assert ("king_route", "White king route a1-a2 to entry b5") in found
    found = rule_findings(chess.Board("6nq/6pp/8/2p5/8/8/8/K6k w - - 0 1"))
    assert not any(kind == "king_route" for kind, _ in found)


def test_a_false_finding_is_incorrect_and_unsure() -> None:
    board = chess.Board(CARLSBAD)
    out = label(board, "isolated", "White isolated pawn d4")
    assert out["verdict"] == "incorrect" and out["confidence"] == "unsure"
    assert out["meaning"] == ""


def test_the_meaning_pass_drops_space_findings_in_sparse_endgames() -> None:
    board = chess.Board("6k1/5ppp/8/8/8/8/1B3PPP/6K1 w - - 0 1")
    out = label(board, "diagonal", "White bishop b2 on open diagonal a1-h8")
    assert out["verdict"] == "correct" and out["meaning"] == "not meaningful"
    kept = label(chess.Board(CARLSBAD), "structure", "White structure: carlsbad")
    assert kept["meaning"] == "meaningful" and kept["confidence"] == "sure"


def test_kappa() -> None:
    assert kappa(["c", "c", "i", "i"], ["c", "i", "i", "i"]) == pytest.approx(0.5)
    assert kappa(["c", "c"], ["c", "c"]) == 1.0
    assert kappa(["c", "i"], ["i", "c"]) == pytest.approx(-1.0)
    assert kappa([], []) is None


def test_gate() -> None:
    assert gate(0.85, {"hole": 0.9, "passed": 0.7})
    assert not gate(0.79, {"hole": 0.9})
    assert not gate(0.9, {"hole": 0.69})


def _labels() -> list[dict[str, str]]:
    rows = [{"id": f"a{i}", "kind": "hole", "confidence": "sure"} for i in range(100)]
    rows += [{"id": f"b{i}", "kind": "passed", "confidence": "sure"} for i in range(10)]
    rows += [{"id": f"c{i}", "kind": "seventh", "confidence": "sure"} for i in range(2)]
    rows[50]["confidence"] = "unsure"
    return rows


def test_the_sample_takes_a_share_per_kind_and_every_unsure_label() -> None:
    picked = sample(_labels(), seed=7)
    kinds = Counter(r["kind"] for r in picked)
    assert kinds["hole"] in (20, 21) and kinds["passed"] == 3 and kinds["seventh"] == 2
    assert "a50" in {r["id"] for r in picked}
    assert len({r["id"] for r in picked}) == len(picked)


def test_the_sample_is_shuffled_with_a_fixed_seed() -> None:
    first = [r["id"] for r in sample(_labels(), seed=7)]
    assert first == [r["id"] for r in sample(_labels(), seed=7)]
    assert first != [r["id"] for r in sample(_labels(), seed=8)]
    assert first != sorted(first)


def test_every_third_round_samples_twice_as_many() -> None:
    kinds = Counter(r["kind"] for r in sample(_labels(), seed=7, round_no=3))
    assert kinds["hole"] >= 40 and kinds["passed"] == 4


def _used() -> list[dict[str, str]]:
    rows = [{"id": f"h{i}", "kind": "hole", "confidence": "sure", "use": "0"} for i in range(20)]
    rows += [{"id": f"u{i}", "kind": "hole", "confidence": "sure", "use": "1.0"} for i in range(20)]
    rows += [{"id": f"p{i}", "kind": "passed", "confidence": "sure", "use": ""} for i in range(60)]
    return rows


def test_the_cut_keeps_the_size_and_favours_unused_square_findings() -> None:
    picked = sample(_used(), seed=3, round_no=2, size=10)
    assert len(picked) == 10 and len({r["id"] for r in picked}) == 10
    unused = sum(r["id"].startswith("h") for r in picked)
    assert unused > sum(r["id"].startswith("u") for r in picked)
    again = [r["id"] for r in sample(_used(), seed=3, round_no=2, size=10)]
    assert [r["id"] for r in picked] == again


def test_the_cut_leaves_a_small_sample_whole() -> None:
    assert len(sample(_labels(), seed=7, size=500)) == len(sample(_labels(), seed=7))
