"""Tests for the concept relevance probe (G5g): edits, control, AUC, threshold, labels."""

from collections import Counter

import chess
import pytest

from premove_chess import concepts
from premove_ml.concept_relevance import (
    Finding,
    auc,
    control,
    edit,
    not_meaningful,
    parse_claim,
    present,
    specificity,
    threshold,
)

MIDDLEGAMES = [
    "r1bq1rk1/pp2bppp/2p2n2/3p4/3P4/2NBPN2/PP3PPP/R2QK2R w KQ - 0 1",
    "r1bq1rk1/pp1n1pbp/5np1/3p4/PP1Pp3/4P1P1/3N1PBP/RNBQ1RK1 w - - 1 12",
    "rnq2rk1/2pbb1pp/p2p2n1/1P1Pp3/4Pp2/1BNQ1N2/1PPB1PPP/R4RK1 w - - 1 14",
    "2r2rk1/1b2qppp/p3pn2/1p6/3N4/1B2P3/PP2QPPP/2RR2K1 b - - 0 18",
    "3r2k1/pp3ppp/2n5/2Np4/3P4/6P1/PP3P1P/2R3K1 w - - 0 25",
    "r1bqr1k1/pp3pbp/3pp1p1/1P6/P4N2/B2P1N1P/5PP1/3Q1RK1 b - - 1 16",
    "rnb1k2r/pp3ppp/8/2bn4/8/5N2/PP3PPP/RNB1KB1R w KQkq - 0 9",
]


def detected(board: chess.Board) -> list[Finding]:
    """Every finding of the six kinds that the detectors report."""
    out = [Finding("hole", h.color, h.square) for h in concepts.holes(board)]
    out += [Finding("outpost", o.color, o.square) for o in concepts.outposts(board)]
    out += [Finding("open_file", f.color, f.file) for f in concepts.usable_open_files(board)]
    out += [
        Finding("half_open_file", h.color, h.file) for h in concepts.usable_half_open_files(board)
    ]
    out += [Finding("isolated", p.color, p.square) for p in concepts.isolated_pawns(board)]
    out += [Finding("backward", p.color, p.square) for p in concepts.backward_pawns(board)]
    return out


def test_edits_give_valid_boards_and_remove_the_concept() -> None:
    made: Counter[str] = Counter()
    for fen in MIDDLEGAMES:
        board = chess.Board(fen)
        for f in detected(board):
            assert present(board, f)
            edited = edit(board, f)
            if edited is None:
                continue
            made[f.kind] += 1
            assert edited.is_valid()
            assert edited.turn == board.turn
            assert len(edited.piece_map()) == len(board.piece_map()) + 1
            assert not present(edited, f)
            assert f not in detected(edited)
    assert set(made) == {"hole", "outpost", "open_file", "half_open_file", "isolated", "backward"}


def test_the_control_keeps_the_concept_far_from_it() -> None:
    for fen in MIDDLEGAMES:
        board = chess.Board(fen)
        for f in detected(board):
            kept = control(board, f)
            if edit(board, f) is None:
                continue  # Eight pawns of that colour already: no pawn fits.
            assert kept is not None
            assert kept.is_valid()
            assert present(kept, f)
            assert f in detected(kept)
            added = set(kept.piece_map()) - set(board.piece_map())
            assert len(added) == 1
            square = added.pop()
            file = f.where if f.kind.endswith("file") else chess.square_file(f.where)
            assert abs(chess.square_file(square) - file) >= 2


def test_an_edit_that_checks_the_side_not_to_move_is_skipped() -> None:
    # A d3 pawn would check the black king on c4. The edit takes f3.
    board = chess.Board("8/8/8/8/2k1P3/8/8/K7 w - - 0 1")
    f = Finding("isolated", chess.WHITE, chess.E4)
    edited = edit(board, f)
    assert edited is not None
    assert edited.piece_at(chess.F3) == chess.Piece(chess.PAWN, chess.WHITE)
    assert edited.piece_at(chess.D3) is None


def test_no_empty_square_means_no_edit() -> None:
    # Every square on the e-file from e2 to e7 is taken.
    board = chess.Board("4k3/4r3/4n3/4b3/4q3/4N3/4R3/R3K3 w - - 0 1")
    assert edit(board, Finding("open_file", chess.WHITE, 4)) is None


def test_the_hole_edit_adds_a_pawn_of_the_side_that_owns_the_hole() -> None:
    board = chess.Board(MIDDLEGAMES[6])
    edited = edit(board, Finding("hole", chess.WHITE, chess.D3))
    assert edited is not None
    added = set(edited.piece_map()) - set(board.piece_map())
    assert [edited.piece_at(s) for s in added] == [chess.Piece(chess.PAWN, chess.WHITE)]


def test_auc_counts_pairs_with_half_for_ties() -> None:
    assert auc([3, 4], [1, 2]) == 1.0
    assert auc([1, 2], [3, 4]) == 0.0
    assert auc([1, 1], [1, 1]) == 0.5
    assert auc([3, 1], [2, 0]) == 0.75
    assert auc([2, 1], [2, 0]) == 0.625


def test_threshold_keeps_ninety_percent_of_meaningful() -> None:
    values = [float(v) for v in range(1, 11)]
    assert threshold(values) == 2.0
    assert sum(v >= threshold(values) for v in values) == 9
    assert threshold([5.0]) == 5.0


def test_specificity_compares_the_best_move_with_the_others() -> None:
    assert specificity([100, 10, 20]) == 85.0
    assert specificity([-50, 50]) == 0.0
    assert specificity([30]) is None


@pytest.mark.parametrize(
    ("note", "expected"),
    [
        ("Endgame, not meaningful", True),
        ("[Claude] True, but no White rook or queen is near the b-file. Minor.", True),
        ("Occupied by own pawn, so a weak pawn, not a hole", True),
        ("A rim square", True),
        ("", False),
        ("Good square for the knight", False),
    ],
)
def test_note_phrases_mark_not_meaningful(note: str, expected: bool) -> None:
    assert not_meaningful(note) is expected


def test_parse_claim_reads_side_square_and_file() -> None:
    board = chess.Board(MIDDLEGAMES[3])
    assert parse_claim(board, "hole", "White hole d3") == Finding("hole", chess.WHITE, chess.D3)
    assert parse_claim(board, "outpost", "Black outpost d5 with its knight") == Finding(
        "outpost", chess.BLACK, chess.D5
    )
    assert parse_claim(board, "half_open_file", "Black half-open file e") == Finding(
        "half_open_file", chess.BLACK, 4
    )
    assert parse_claim(board, "open_file", "open file c") == Finding("open_file", chess.BLACK, 2)
