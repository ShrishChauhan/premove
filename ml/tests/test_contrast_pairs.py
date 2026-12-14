"""Tests for contrasting pairs: material, grades, the pair rule, labels and the audit folder."""

import json
from pathlib import Path

import chess
import pytest

from premove_ml.contrast_pairs import (
    Candidate,
    Pair,
    _first_moves,
    _pawn_reach,
    balanced,
    band,
    candidates,
    claude_label,
    grade,
    material,
    one_story,
    pawn_ending,
    pick,
    quiet,
    same_material,
    score,
    wide_reach,
    write_folder,
    write_sample,
)
from premove_ml.sts_agreement import _read_csv

# White isolated pawn d4 that Black's knight reaches, in a full middlegame.
IQP = "r1bq1rk1/pp2bppp/2n1pn2/8/3P4/2NB1N2/PP3PPP/R1BQ1RK1 w - - 0 10"
# The same pawn skeleton for White, but Black has no piece that gets at d4 in 3 moves.
FAR = "6k1/1p3ppp/8/p7/3P4/8/PP3PPP/6K1 w - - 0 1"


def test_material_sums_piece_values_without_kings() -> None:
    assert material(chess.Board()) == 2 * (8 + 3 + 3 + 3 + 3 + 5 + 5 + 9)
    assert material(chess.Board("4k3/8/8/8/8/8/8/4K3 w - - 0 1")) == 0
    assert material(chess.Board("4k3/8/8/8/8/8/3P4/2RQK3 w - - 0 1")) == 15


def test_material_match_needs_three_points_and_the_same_queens() -> None:
    a = chess.Board("4k3/8/8/8/8/8/3P4/2R1K3 w - - 0 1")
    assert same_material(a, chess.Board("4k3/8/8/8/8/8/3P4/2N1K3 w - - 0 1"))
    assert not same_material(a, chess.Board("4k3/8/8/8/8/8/8/4K3 w - - 0 1"))
    rook_pawns = chess.Board("4k3/8/8/8/8/8/PPPP4/R3K3 w - - 0 1")
    queen = chess.Board("4k3/8/8/8/8/8/8/3QK3 w - - 0 1")
    assert material(rook_pawns) == material(queen)
    assert not same_material(rook_pawns, queen)


def test_balanced_allows_two_points_either_way() -> None:
    assert balanced(chess.Board())
    assert balanced(chess.Board("4k3/8/8/8/8/8/PP6/4K3 w - - 0 1"))
    assert not balanced(chess.Board("4k3/8/8/8/8/8/8/1N2K3 w - - 0 1"))


def test_a_rook_or_king_near_the_pawn_puts_it_in_reach() -> None:
    rook = chess.Board("6k1/1p3ppp/8/p7/3P4/8/PP3PPP/3r2K1 w - - 0 1")
    found = [c for c in candidates(rook) if c.text == "White isolated pawn d4"]
    assert found[0].reach == 1 and found[0].grade == "A"
    king = chess.Board("8/1p3ppp/8/p3k3/3P4/8/PP3PPP/6K1 w - - 0 1")
    found = [c for c in candidates(king) if c.text == "White isolated pawn d4"]
    assert found[0].reach == 1


@pytest.mark.parametrize(
    "fen",
    [
        "4k3/8/4q3/8/8/8/P7/R3K3 b - - 0 1",  # Pair 27: Qxa2 Rxa2.
        "8/8/8/8/8/1k6/P7/R3K3 b - - 0 1",  # The king never takes a defended pawn.
    ],
)
def test_a_capture_that_loses_material_does_not_reach_the_pawn(fen: str) -> None:
    board = chess.Board(fen)
    assert _pawn_reach(board, chess.WHITE, chess.A2) == 1
    assert _pawn_reach(board, chess.WHITE, chess.A2, safe=True) is None


def test_a_reached_file_in_a_sparse_endgame_is_neither() -> None:
    board = chess.Board("2r3k1/5ppp/8/8/8/8/5PPP/2R3K1 w - - 0 1")
    assert grade(board, "open_file", "White open file c", 0)[0] == ""
    assert grade(board, "open_file", "White open file d", None)[0] == "B"
    assert grade(board, "open_file", "White open file c", None)[0] == ""


def test_an_out_of_reach_square_with_a_piece_on_it_is_neither() -> None:
    board = chess.Board(IQP)
    assert grade(board, "hole", "White hole e4", None)[0] == "B"
    assert grade(board, "hole", "White hole d3", None)[0] == ""


def test_band_is_the_mean_rating_in_400_point_steps() -> None:
    assert band(1400, 1600) == band(1300, 1500) == 3
    assert band(1590, 1610) == 4


def test_an_isolated_pawn_in_reach_is_grade_a() -> None:
    found = [c for c in candidates(chess.Board(IQP)) if c.kind == "isolated"]
    assert [c.text for c in found] == ["White isolated pawn d4"]
    assert found[0].grade == "A"
    assert found[0].reach is not None and found[0].reach <= 2
    assert "matters" in found[0].line


def test_an_isolated_pawn_out_of_reach_is_grade_b() -> None:
    found = [c for c in candidates(chess.Board(FAR)) if c.text == "White isolated pawn d4"]
    assert found and found[0].grade == "B"
    assert found[0].reach is None
    assert "does not matter" in found[0].line


def test_a_rim_outpost_is_grade_b_and_reach_three_is_neither() -> None:
    board = chess.Board("4k3/8/8/1p6/P7/8/8/1N2K3 w - - 0 1")
    assert grade(board, "outpost", "White outpost a5 on the rim", 2)[0] == "B"
    middle = chess.Board(IQP)
    assert grade(middle, "isolated", "White isolated pawn d4", 3)[0] == ""
    assert grade(middle, "isolated", "White isolated pawn d4", 1)[0] == "A"
    assert grade(middle, "isolated", "White isolated pawn d4", None)[0] == "B"


def test_an_open_file_no_rook_reaches_is_a_candidate() -> None:
    board = chess.Board("6k1/pp3ppp/8/8/8/8/PP3PPP/6K1 w - - 0 1")
    files = [c for c in candidates(board) if c.kind == "open_file"]
    assert {c.text for c in files} == {
        f"{s} open file {f}" for s in ("White", "Black") for f in "cde"
    }
    assert all(c.reach is None for c in files)


def cand(fen: str, kind: str, grade_: str, text: str = "White hole e5") -> Candidate:
    return Candidate(fen, kind, text, 1 if grade_ == "A" else None, grade_, f"{text} line.")


POOL_A = "r1bq1rk1/pp2bppp/2n1pn2/8/3P4/2NB1N2/PP3PPP/R1BQ1RK1 w - - 0 1"
POOL_B = "r1bq1rk1/pp2bppp/2n1pn2/8/3P4/2NB1N2/PP3PPP/R1BQ1RK1 b - - 0 1"
POOL_C = "r1b2rk1/pp2bppp/2n1pn2/8/3P4/2NB1N2/PP3PPP/R1B2RK1 w - - 0 1"


def test_pick_pairs_a_with_b_of_the_same_kind_material_and_band() -> None:
    pool = {
        POOL_A: (3, [cand(POOL_A, "hole", "A")]),
        POOL_B: (3, [cand(POOL_B, "hole", "B"), cand(POOL_B, "outpost", "A")]),
        POOL_C: (3, [cand(POOL_C, "hole", "B")]),
    }
    pairs = pick(pool, seed=1, total=30)
    assert len(pairs) == 1
    assert pairs[0].kind == "hole"
    assert (pairs[0].a.fen, pairs[0].b.fen) == (POOL_A, POOL_B)


def test_pick_skips_other_bands_and_b_boards_with_a_finding_of_the_kind() -> None:
    pool = {
        POOL_A: (3, [cand(POOL_A, "hole", "A")]),
        POOL_B: (4, [cand(POOL_B, "hole", "B")]),
        POOL_C: (3, [cand(POOL_C, "hole", "B"), cand(POOL_C, "hole", "A", "Black hole d4")]),
    }
    assert pick(pool, seed=1, total=30) == []


def test_pick_uses_each_position_once() -> None:
    pool = {
        POOL_A: (3, [cand(POOL_A, "hole", "A"), cand(POOL_A, "outpost", "A")]),
        POOL_B: (3, [cand(POOL_B, "hole", "B"), cand(POOL_B, "outpost", "B")]),
    }
    pairs = pick(pool, seed=1, total=30)
    assert len(pairs) == 1


def pair(a_first: bool = True) -> Pair:
    a = Candidate(IQP, "isolated", "White isolated pawn d4", 1, "A", "A line.")
    b = Candidate(FAR, "isolated", "White isolated pawn d4", None, "B", "B line.")
    return Pair(1, "isolated", a, b, 3, a_first)


def test_claude_labels_a_checked_pair_clear() -> None:
    assert claude_label(pair()) == ("clear", "")


def test_claude_labels_a_pair_unclear_when_pass_one_misses_a_finding() -> None:
    p = pair()
    wrong = Candidate(FAR, "isolated", "White isolated pawn b2", None, "B", "B line.")
    label, why = claude_label(Pair(1, "isolated", p.a, wrong, 3, True))
    assert label == "unclear"
    assert "pass 1" in why


@pytest.mark.parametrize("a_first", [True, False])
def test_the_folder_hides_the_answer_and_scores_picks(tmp_path: Path, a_first: bool) -> None:
    write_folder([pair(a_first)], tmp_path)
    claims = _read_csv(tmp_path / "audit-claims.csv")
    assert len(claims) == 1
    first = IQP if a_first else FAR
    assert claims[0]["analysis_url"].endswith(first.replace(" ", "_"))
    assert claims[0]["claim"] == "In which position does the isolated pawn matter?"
    hidden = json.loads((tmp_path / "audit-hidden.json").read_text("utf-8"))
    assert "A line." in hidden["claim-1"]
    assert json.loads((tmp_path / "audit-labels.json").read_text("utf-8"))["verdicts"] == [
        "1",
        "2",
        "unclear",
    ]
    rows = _read_csv(tmp_path / "pairs.csv")
    assert rows[0]["claude"] == "clear"
    claims[0]["your_verdict"] = "1" if a_first else "2"
    from premove_ml.sts_agreement import _write_csv

    _write_csv(tmp_path / "audit-claims.csv", list(claims[0]), claims)
    assert score(rows, tmp_path) == {"answered": 1, "agree": 1, "picked_a": 1, "rate": 1.0}


def test_the_sample_takes_a_share_per_kind(tmp_path: Path) -> None:
    write_folder([pair()], tmp_path)
    n = write_sample(_read_csv(tmp_path / "pairs.csv"), tmp_path, tmp_path / "audit", seed=1)
    assert n == 1
    assert (tmp_path / "audit" / "audit-hidden.json").exists()
    assert len(_read_csv(tmp_path / "audit" / "audit-claims.csv")) == 1


def test_claude_s_board_reading_overrides_the_code_label(tmp_path: Path) -> None:
    write_folder([pair()], tmp_path, {"1": "unclear: a rook takes the pawn first"})
    row = _read_csv(tmp_path / "pairs.csv")[0]
    assert (row["claude"], row["confidence"]) == ("unclear", "unsure")
    assert row["reason"] == "[Claude] a rook takes the pawn first"


# A quiet middlegame: no check, nothing hangs, no far pawn, kings safe.
QUIET = IQP


def test_a_quiet_board_with_a_level_eval_passes() -> None:
    assert quiet(chess.Board(QUIET), 30, None) == ""


@pytest.mark.parametrize(
    ("fen", "cp", "mate", "reason"),
    [
        ("4k3/8/8/8/8/8/4r3/4K3 w - - 0 1", 0, None, "check"),
        ("4k3/8/8/3n4/8/4N3/8/4K3 w - - 0 1", 0, None, "capture"),
        ("4k3/8/2p5/3n4/8/1B6/8/4K3 w - - 0 1", 0, None, ""),
        ("4k3/8/2p5/3r4/8/1B6/8/4K3 w - - 0 1", 0, None, "capture"),
        ("4k3/8/8/8/8/2p5/8/4K3 w - - 0 1", 0, None, "pawn"),
        ("4k3/1P6/8/8/8/8/8/4K3 w - - 0 1", 0, None, "pawn"),
        ("4k3/8/8/8/8/8/6K1/5r2 b - - 0 1", 0, None, "capture"),
        ("6k1/5ppp/8/8/8/8/5PPP/1q1r2K1 w - - 0 1", 0, None, "check"),
        ("6k1/5ppp/8/8/3b3q/8/5PPP/6K1 w - - 0 1", 0, None, "king"),
        ("6k1/5ppp/8/8/7q/8/5PPP/6K1 w - - 0 1", 0, None, ""),
        (QUIET, 151, None, "eval"),
        (QUIET, -151, None, "eval"),
        (QUIET, None, 3, "eval"),
        (QUIET, None, None, "eval"),
    ],
)
def test_each_quiet_check_names_its_failure(
    fen: str, cp: int | None, mate: int | None, reason: str
) -> None:
    assert quiet(chess.Board(fen), cp, mate) == reason


def test_a_board_with_only_kings_and_pawns_is_a_pawn_ending() -> None:
    assert pawn_ending(chess.Board("4k3/pp6/8/8/8/8/PP6/4K3 w - - 0 1"))
    assert not pawn_ending(chess.Board("4k3/pp6/8/8/8/8/PP6/3NK3 w - - 0 1"))
    assert not pawn_ending(chess.Board())


def lines(board: chess.Board, *items: tuple[str, float]) -> list[tuple[chess.Move, float]]:
    return [(chess.Move.from_uci(uci), value) for uci, value in items]


def test_a_quiet_board_with_two_close_moves_tells_no_one_story() -> None:
    board = chess.Board(IQP)
    assert not one_story(board, lines(board, ("a2a3", 30), ("h2h3", 20)))
    assert not one_story(board, lines(board, ("a2a3", 30), ("h2h3", -69)))


@pytest.mark.parametrize(
    ("fen", "best", "gap"),
    [
        (IQP, "a2a3", 100),  # One move beats the rest by 100 cp.
        ("4k3/8/8/8/8/8/8/R3K3 w - - 0 1", "a1a8", 0),  # The best move checks.
        ("4k3/8/8/3n4/8/2B5/8/4K3 w - - 0 1", "c3d4", 0),  # Plain control: no story.
        ("4k3/8/8/3n4/8/4N3/8/4K3 w - - 0 1", "e3d5", 0),  # The best move takes a knight.
    ],
)
def test_one_story_fails_a_gap_a_check_or_a_piece_capture(fen: str, best: str, gap: int) -> None:
    board = chess.Board(fen)
    found = one_story(board, lines(board, (best, 50), ("e1d1", 50 - gap)))
    assert found == (best != "c3d4")


def test_a_pawn_capture_with_a_close_second_move_is_no_story() -> None:
    board = chess.Board("4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1")
    assert not one_story(board, lines(board, ("e4d5", 40), ("e1d1", 0)))


def test_one_legal_move_is_one_story() -> None:
    board = chess.Board(IQP)
    assert one_story(board, lines(board, ("a2a3", 0)))


def test_castling_counts_as_a_first_move_for_file_reach() -> None:
    board = chess.Board("4k3/8/8/8/8/8/5PPP/4K2R w K - 0 1")
    assert concepts_file_reach(board) is None
    assert wide_reach(board, "open_file", "White open file d") == 2  # O-O, Rf1-d1.


def test_illegal_castling_leaves_only_the_king_stepping_aside() -> None:
    board = chess.Board("4k3/8/b7/8/8/8/5PPP/4K2R w K - 0 1")  # The a6 bishop hits f1.
    moves = _first_moves(board, "open_file", "White open file d")
    assert not any(board.is_castling(m) for m in moves)
    assert {m.uci() for m in moves} == {"e1d1", "e1d2", "h2h3", "h2h4"}
    assert wide_reach(board, "open_file", "White open file d") == 2  # Kd2, then Rd1.


def test_an_own_blocker_that_steps_off_the_line_opens_the_route() -> None:
    board = chess.Board("7k/8/8/4P1P1/5B2/4P1P1/8/K7 w - - 0 1")
    assert wide_reach(board, "hole", "Black hole d6") == 2  # e5-e6, then Bd6.
    assert wide_reach(board, "hole", "Black hole a6") is None


def test_a_b_grade_with_a_wide_route_loses_its_grade() -> None:
    board = chess.Board("r5k1/5ppp/8/8/8/8/5PPP/4K2R w K - 0 1")
    found = {c.text: c for c in candidates(board)}
    assert found["White open file d"].reach is None
    assert found["White open file d"].grade == ""


def concepts_file_reach(board: chess.Board) -> int | None:
    from premove_chess import concepts

    return concepts.file_reach(board, chess.WHITE, 3)
