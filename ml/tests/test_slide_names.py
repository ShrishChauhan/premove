"""Naming a slide: the cost of each change and the choice of one."""

import pytest

from premove_ml import slide_names as sn
from premove_ml.slide_model import ALL_INPUTS as INPUTS

TERMS = {
    "intercept": 1.0,
    "terms": [
        {"inputs": ["bishop_pair_own"], "edges": [[-0.5, 0.5]], "scores": [2.0, 0.0, -2.0]},
        {"inputs": ["doubled_own"], "edges": [[0.5]], "scores": [0.0, 0.4]},
        {
            "inputs": ["bishop_pair_own", "phase"],
            "edges": [[-0.5], [6.0]],
            "scores": [[0.0, 1.0], [0.0, 0.0]],
        },
    ],
}


def row(**changes: float) -> dict[str, float]:
    return dict.fromkeys(INPUTS, 0.0) | {"phase": 10.0} | changes


def test_costs_include_pairs_and_come_most_costly_first() -> None:
    got = sn.costs(TERMS, row(doubled_own=1, bishop_pair_own=-1))
    assert list(got.items()) == [("bishop_pair_own", 3.0), ("doubled_own", 0.4)]


def test_unchanged_ideas_have_no_cost() -> None:
    assert sn.costs(TERMS, row()) == {}


def test_name_needs_half_a_point() -> None:
    assert sn.name({"bishop_pair_own": 3.0, "doubled_own": 0.4}) == "bishop_pair_own"
    assert sn.name({"doubled_own": 0.4}) is None
    assert sn.name({}) is None


def test_holes_are_never_the_name() -> None:
    assert sn.name({"hole_own": 2.0, "doubled_own": 0.6}) == "doubled_own"


def test_slide_row_counts_own_moves_and_the_net_loss() -> None:
    start = "r1bqkb1r/ppppnpp1/2n4p/4p3/2B1P3/2N2N2/PPPP1PPP/R1BQK2R w KQkq - 0 5"
    end = "r1bqkb1r/pp1p1pp1/2p3np/3Np3/2P1P3/2P2N2/PP3PPP/R1BQK2R w KQkq - 0 9"
    slide = {"first_ply": 9, "last_ply": 15, "start_fen": start, "end_fen": end}
    got = sn.slide_row(slide | {"dump_start": 61.0, "dump_end": 46.7})
    assert got["length"] == 4
    assert got["bishop_pair_own"] == -1
    assert got["doubled_own"] == 2
    assert got["loss"] == pytest.approx(14.3)


def test_a_plan_idea_sums_both_sides_and_its_parts() -> None:
    terms = {
        "intercept": 0.0,
        "terms": [
            {"inputs": ["shelter_own"], "edges": [[-0.5]], "scores": [1.0, 0.0]},
            {"inputs": ["king_files_opp"], "edges": [[0.5]], "scores": [0.0, -0.25]},
        ],
    }
    assert sn.costs(terms, row(shelter_own=-1, king_files_opp=1)) == {"king safety": 0.75}
