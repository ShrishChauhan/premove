"""Slow slides (c8): quiet multi-move losses with no single mistake."""

from collections.abc import Sequence
from typing import Any

import chess
import pytest
from fixture_data import names, read_cases, read_fixture

from premove_chess.slides import Finding, OwnMove, detector_diff, find_slides, findings

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
# START without Black's b8 knight: White is a knight up.
KNIGHT_UP = "r1bqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
# Six White pawns each. EVEN has a c2 pawn beside d4. ISOLANI has it on f2 instead.
EVEN = "rnbqkbnr/pp1p2pp/8/8/3P4/8/PPP3PP/RNBQKBNR w KQkq - 0 1"
ISOLANI = "rnbqkbnr/pp1p2pp/8/8/3P4/8/PP3PPP/RNBQKBNR w KQkq - 0 1"


CASES = read_cases("slides.json", "cases")
FIXTURE_FENS: dict[str, str] = read_fixture("slides.json")["fens"]


def moves(
    wins: Sequence[float], drops: Sequence[float], fens: Sequence[str] | None = None
) -> list[OwnMove]:
    """Own moves on even plies from 20, each with the win chance before and its drop."""
    fens = fens or [START] * len(wins)
    return [
        OwnMove(ply=20 + 2 * i, fen=fen, win=w, drop=d)
        for i, (w, d, fen) in enumerate(zip(wins, drops, fens, strict=True))
    ]


def test_a_clean_slide_is_found() -> None:
    # 60 to 47 over 4 quiet moves, still 47 two moves after the end.
    found = find_slides(moves([60, 57, 54, 50, 47, 47, 47], [3, 3, 4, 3, 0, 0, 0]))

    assert len(found) == 1
    slide = found[0]
    assert (slide.first_ply, slide.last_ply) == (20, 26)
    assert slide.net == 13
    assert slide.worst_ply == 24
    assert slide.worst_drop == 4


def test_a_mistake_breaks_the_run() -> None:
    assert find_slides(moves([60, 57, 54, 42, 40, 40, 40], [3, 3, 12, 2, 0, 0, 0])) == []


def test_a_material_change_does_not_count() -> None:
    fens = [START] * 3 + [KNIGHT_UP] * 4
    assert find_slides(moves([60, 57, 54, 50, 47, 47, 47], [3, 3, 4, 3, 0, 0, 0], fens)) == []


def test_a_loss_that_recovers_fails_the_hold_check() -> None:
    assert find_slides(moves([60, 57, 54, 50, 47, 55, 58], [3, 3, 4, 3, 0, 0, 0])) == []


def test_a_loss_needs_moves_to_check_the_hold() -> None:
    assert find_slides(moves([60, 58, 56, 54, 49, 49], [2, 2, 2, 5, 0, 0])) == []


def test_a_run_starting_at_90_does_not_count() -> None:
    assert find_slides(moves([90, 86, 82, 78, 75, 75, 75], [4, 4, 4, 3, 0, 0, 0])) == []


def test_overlapping_windows_merge_into_the_biggest_net() -> None:
    wins = [70, 67, 64, 61, 58, 55, 58, 55, 55]
    found = find_slides(moves(wins, [3, 3, 3, 3, 3, 0, 3, 0, 0]))

    assert len(found) == 1
    assert found[0].first_ply == 20
    assert found[0].net == 15


def test_fewer_than_three_moves_is_no_slide() -> None:
    assert find_slides(moves([60, 54], [6, 6])) == []


def test_an_isolated_pawn_shows_in_the_findings() -> None:
    assert Finding("isolated", chess.WHITE, chess.D4) in findings(chess.Board(ISOLANI))


def test_the_detector_diff_reports_findings_that_appear_and_go() -> None:
    appeared, gone = detector_diff(EVEN, ISOLANI)

    assert Finding("isolated", chess.WHITE, chess.D4) in appeared
    assert all(f not in findings(chess.Board(EVEN)) for f in appeared)
    assert all(f in findings(chess.Board(EVEN)) for f in gone)


def test_a_slide_carries_its_detector_diff() -> None:
    fens = [EVEN] * 4 + [ISOLANI] * 3
    found = find_slides(moves([60, 57, 54, 50, 47, 47, 47], [3, 3, 4, 3, 0, 0, 0], fens))

    assert Finding("isolated", chess.WHITE, chess.D4) in found[0].appeared
    assert found[0].start_fen == EVEN
    assert found[0].end_fen == ISOLANI


def test_a_finding_reads_as_a_short_phrase() -> None:
    assert Finding("isolated", chess.WHITE, chess.D4).text() == "White isolated pawn d4"


@pytest.mark.parametrize("case", CASES, ids=names(CASES))
def test_python_port_matches_the_shared_fixture(case: dict[str, Any]) -> None:
    fens = [FIXTURE_FENS[key] for key in case.get("fens", ["start"] * len(case["wins"]))]
    found = find_slides(moves(case["wins"], case["drops"], fens))

    assert [
        {
            "firstPly": s.first_ply,
            "lastPly": s.last_ply,
            "startWin": s.start_win,
            "endWin": s.end_win,
            "net": s.net,
            "worstPly": s.worst_ply,
            "worstDrop": s.worst_drop,
        }
        for s in found
    ] == case["slides"]
