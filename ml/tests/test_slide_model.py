"""Quiet windows: the rules, the pick and the row."""

import chess
import numpy as np
import pytest

from premove_chess.slides import OwnMove
from premove_ml import slide_model as sm

START = chess.STARTING_FEN
# The same board with White's e-pawn gone and Black's too: equal material.
OPEN = "rnbqkbnr/pppp1ppp/8/8/8/8/PPPP1PPP/RNBQKBNR w KQkq - 0 5"
PAWN_UP = "rnbqkbnr/pppp1ppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 5"


def own(n: int, first: int = 3, win: float = 50.0, fen: str = START) -> list[OwnMove]:
    return [OwnMove(first + 2 * i, fen, win, 1.0) for i in range(n)]


def test_windows_run_from_three_to_eight_moves() -> None:
    got = sm.windows(own(12), own(12, first=4))
    assert {e - s for s, e in got} == set(range(3, 9))
    assert (0, 3) in got and (0, 9) not in got


def test_a_mistake_by_either_side_ends_the_window() -> None:
    mine, theirs = own(5), own(5, first=4)
    assert (0, 3) in sm.windows(mine, theirs)
    broken = [*theirs[:1], OwnMove(6, START, 50.0, 10.0), *theirs[2:]]
    assert (0, 3) not in sm.windows(mine, broken)


def test_the_move_after_the_window_may_be_a_mistake() -> None:
    mine = [*own(3), OwnMove(9, START, 50.0, 30.0)]
    assert sm.windows(mine, own(4, first=4)) == [(0, 3)]


def test_decided_starts_and_uneven_material_are_out() -> None:
    assert sm.windows(own(4, win=85.0), own(4, first=4)) == []
    mine = [*own(3), OwnMove(9, PAWN_UP, 50.0, 1.0)]
    assert sm.windows(mine, own(4, first=4)) == []


def test_choose_is_fixed_by_the_key() -> None:
    options = [(0, 3), (0, 4), (1, 4)]
    assert sm.choose("a", options) == sm.choose("a", options)
    assert {sm.choose(str(i), options) for i in range(50)} == set(options)
    assert sm.choose("a", []) is None


def test_row_holds_changes_and_a_signed_loss() -> None:
    moves = [*own(3, win=40.0), OwnMove(9, OPEN, 46.0, 0.0)]
    row = sm.window_row(moves, 0, 3)
    assert set(row) == {*sm.ALL_INPUTS, "loss"}
    assert row["loss"] == pytest.approx(-6.0)
    assert row["length"] == 3
    assert row["pieces"] == 32
    assert row["mobility_own"] > 0


def test_values_read_the_board_from_the_side_to_move() -> None:
    white = sm.values("4k3/8/8/3p4/8/8/8/4K3 w - - 0 1")
    black = sm.values("4k3/8/8/3p4/8/8/8/4K3 b - - 0 1")
    assert white["passed_opp"] == 1 and white["passed_own"] == 0
    assert black["passed_own"] == 1 and black["passed_opp"] == 0


def test_row_holds_plan_term_changes_for_both_sides() -> None:
    # White develops a knight, Black gives up castling.
    end = "rnbq1bnr/ppppkppp/8/8/8/5N2/PPPP1PPP/RNBQKB1R w KQ - 2 6"
    row = sm.window_row([*own(3), OwnMove(9, end, 50.0, 0.0)], 0, 3)
    assert row["undeveloped_own"] == -1
    assert row["undeveloped_opp"] == 0
    assert row["castling_opp"] == -2
    assert row["castling_own"] == 0


def test_margin_interval_holds_the_margin() -> None:
    rng = np.random.default_rng(0)
    y = rng.normal(size=2000)
    full, base = y + rng.normal(size=2000) * 0.5, np.zeros(2000)
    low, high = sm.margin_interval([str(i // 2) for i in range(2000)], y, full, base)
    assert low < 0.75 < high
    assert high - low < 0.1
