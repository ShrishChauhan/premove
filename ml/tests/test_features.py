"""Feature tests on hand-built positions. No real puzzle rows. White is the solver unless noted."""

import chess
import pytest

from premove_ml.features import (
    FEATURE_COLUMNS,
    LINE_COLUMNS,
    MOVE_COLUMNS,
    line_features,
    puzzle_features,
)

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
BACK_RANK = "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1"
FORK = "r3k3/8/8/1N6/8/8/8/4K3 w - - 0 1"
PIN = "4k3/7p/2n5/8/8/8/8/4KB2 w - - 0 1"
DISCOVERED = "4k3/8/8/3q4/8/8/6N1/K6B w - - 0 1"
BLOCKED = "4k3/8/8/3q4/8/5P2/6N1/K6B w - - 0 1"
DOUBLE_CHECK = "4k3/8/8/8/4N3/8/8/4R1K1 w - - 0 1"
LADDER = "4k3/8/8/8/8/8/R7/1R4K1 w - - 0 1"
# A puzzle: Rd5 is the opponent's move. Black solves with Nxd5.
HANGING = "4k3/8/8/7R/8/2n5/8/4K3 w - - 0 1"


def feats(fen: str, line: str) -> dict[str, int]:
    return line_features(chess.Board(fen), line.split())


def test_back_rank_mate() -> None:
    f = feats(BACK_RANK, "a1a8")
    assert f["opp_back_rank_weak"] == 1
    assert f["own_back_rank_weak"] == 1
    assert f["opp_king_shield"] == 3
    assert f["opp_king_escapes"] == 2
    assert f["move_is_mate"] == f["line_ends_in_mate"] == 1
    assert f["line_solver_moves"] == f["line_checks"] == 1
    assert (f["own_pawns"], f["own_rooks"], f["opp_pawns"], f["opp_rooks"]) == (3, 1, 3, 0)
    assert f["material_diff"] == f["phase_material"] == 5


def test_knight_fork_hits_king_and_rook_and_wins_it() -> None:
    f = feats(FORK, "b5c7 e8e7 c7a8")
    assert f["move_piece"] == chess.KNIGHT
    assert f["move_is_check"] == 1
    assert f["move_targets"] == 2
    assert f["move_valuable_targets"] == 2
    assert f["move_capture_value"] == 0
    assert f["line_captures"] == 1
    assert f["line_checks"] == 1
    assert f["line_solver_moves"] == 2
    assert f["line_material_gain"] == 5


def test_bishop_pin_counts_after_the_move() -> None:
    f = feats(PIN, "f1b5")
    assert f["opp_pinned"] == 0
    assert f["opp_pinned_after"] == 1


def test_discovered_attack_counts_the_uncovered_target() -> None:
    assert feats(DISCOVERED, "g2h4")["move_discovered_targets"] == 1
    assert feats(BLOCKED, "g2h4")["move_discovered_targets"] == 0


def test_double_check() -> None:
    f = feats(DOUBLE_CHECK, "e4f6")
    assert f["move_checkers"] == 2
    assert f["move_discovered_targets"] == 1


def test_rook_ladder_mate_in_two() -> None:
    f = feats(LADDER, "a2a7 e8f8 b1b8")
    assert f["line_solver_moves"] == 2
    assert f["line_checks"] == 1
    assert f["line_ends_in_mate"] == 1
    assert f["move_is_mate"] == 0


def test_puzzle_plays_the_first_move_and_black_solves() -> None:
    f = puzzle_features(HANGING, "h5d5 c3d5")
    assert f["opp_hanging"] == 1
    assert f["own_hanging"] == 0
    assert f["move_piece"] == chess.KNIGHT
    assert f["move_capture_value"] == 5
    assert f["material_diff"] == -2
    assert f["line_material_gain"] == 5


def test_material_and_mobility_after_one_e4_e5() -> None:
    f = puzzle_features(START, "e2e4 e7e5")
    assert f["own_pawns"] == f["opp_pawns"] == 8
    assert f["material_diff"] == 0
    assert f["phase_material"] == 62
    assert f["own_in_check"] == 0
    assert f["own_mobility"] == 20
    assert f["opp_mobility"] == 30
    assert f["move_piece"] == chess.PAWN


def _mirror_line(line: str) -> list[str]:
    out = []
    for uci in line.split():
        m = chess.Move.from_uci(uci)
        out.append(
            chess.Move(
                chess.square_mirror(m.from_square), chess.square_mirror(m.to_square), m.promotion
            ).uci()
        )
    return out


@pytest.mark.parametrize(
    ("fen", "line"),
    [
        (BACK_RANK, "a1a8"),
        (FORK, "b5c7 e8e7 c7a8"),
        (PIN, "f1b5 h7h6 b5c6"),
        (DISCOVERED, "g2h4 e8e7 h1d5"),
        (DOUBLE_CHECK, "e4f6"),
        (LADDER, "a2a7 e8f8 b1b8"),
    ],
)
def test_mirrored_position_gives_the_same_features(fen: str, line: str) -> None:
    mirrored = line_features(chess.Board(fen).mirror(), _mirror_line(line))
    assert mirrored == feats(fen, line)


def test_columns_are_fixed_and_values_are_ints() -> None:
    board = chess.Board(FORK)
    f = line_features(board, ["b5c7"])
    assert tuple(f) == FEATURE_COLUMNS
    assert len(FEATURE_COLUMNS) == 53
    assert all(type(v) is int for v in f.values())
    assert board.fen() == FORK


def test_empty_line_gives_zero_move_and_line_columns() -> None:
    f = line_features(chess.Board(FORK), [])
    assert all(f[c] == 0 for c in MOVE_COLUMNS + LINE_COLUMNS)
    assert f["own_knights"] == 1


def test_illegal_move_names_the_ply_only() -> None:
    with pytest.raises(ValueError, match="illegal move at ply 2") as err:
        puzzle_features(START, "e2e4 e2e4")
    assert "/" not in str(err.value)


def test_invalid_fen() -> None:
    with pytest.raises(ValueError, match="invalid FEN"):
        puzzle_features("not a fen", "e2e4 e7e5")
