"""The G6 pawn contrast rule: the played move creates a pawn weakness that the best move does not."""

import chess
import pytest

from premove_chess.pawn_contrast import PawnWeakness, created_weakness, new_weaknesses

# White to move. c3-c4 leaves d3 behind its neighbours, and the e5 pawn guards d4: backward.
BACKWARD = "3q1rk1/pp3ppp/2pp4/4p3/4P3/2PP1N2/PP4PP/3Q1RK1 w - - 0 1"
# White to move. b3xc4 leaves a2 with no b-pawn: isolated. Black takes back with d5xc4.
ISOLATED = "3q1rk1/pp3ppp/4p3/3p4/2pP4/1P2PN2/P4PPP/3Q1RK1 w - - 0 1"
# BACKWARD with the queens off: an ending with few pieces.
ENDING = "5rk1/pp3ppp/2pp4/4p3/4P3/2PP1N2/PP4PP/5RK1 w - - 0 1"
# BACKWARD with a Black pawn on g4 that wins the f3 knight before any move.
LOOSE = "3q1rk1/pp3p1p/2pp4/4p3/4P1p1/2PP1N2/PP4PP/3Q1RK1 w - - 0 1"
# BACKWARD with a b4 knight that only the c3 pawn guards against the b8 rook.
GUARD = "1r1q1rk1/p4ppp/2pp4/4p3/1N2P3/2PP1N2/PP4PP/3Q1RK1 w - - 0 1"
# White to move. d2xc3 doubles the c-pawns and isolates both. The c7 pawn stops them.
DOUBLED = "4k3/2p5/8/8/8/2n5/2PP4/4K3 w - - 0 1"
# DOUBLED with no Black pawn: the c-pawns are passed.
PASSED = "4k3/8/8/8/8/2n5/2PP4/4K3 w - - 0 1"

QUIET = ["h2h3", "h7h6", "f3d2", "f8e8"]
D3 = PawnWeakness("backward", chess.D3, chess.WHITE)
A2 = PawnWeakness("isolated", chess.A2, chess.WHITE)


def test_new_weaknesses_name_each_pawn_and_kind() -> None:
    board = chess.Board(DOUBLED)

    assert new_weaknesses(board, chess.Move.from_uci("d2c3")) == [
        PawnWeakness("isolated", chess.C2, chess.WHITE),
        PawnWeakness("isolated", chess.C3, chess.WHITE),
        PawnWeakness("doubled", chess.C2, chess.WHITE),
        PawnWeakness("doubled", chess.C3, chess.WHITE),
    ]


def test_passed_pawns_are_no_weakness() -> None:
    assert new_weaknesses(chess.Board(PASSED), chess.Move.from_uci("d2c3")) == []


def test_a_quiet_push_that_leaves_a_backward_pawn_is_found() -> None:
    assert created_weakness(BACKWARD, QUIET, "c3c4", ["h7h6", "h2h3"]) == D3


def test_a_trade_that_isolates_a_pawn_is_found() -> None:
    reply = ["d5c4", "f3d2", "h7h6", "h2h3"]

    assert created_weakness(ISOLATED, QUIET, "b3c4", reply) == A2


def test_the_same_move_creates_nothing_new() -> None:
    assert created_weakness(BACKWARD, ["c3c4"], "c3c4") is None


def test_a_played_move_that_weakens_nothing_misses_nothing() -> None:
    assert created_weakness(BACKWARD, ["c3c4"], "h2h3") is None


def test_a_best_line_that_creates_the_weakness_later_does_not_count() -> None:
    assert created_weakness(BACKWARD, ["h2h3", "h7h6", "c3c4"], "c3c4") is None


def test_a_capture_in_the_best_line_drops_the_row() -> None:
    assert created_weakness(BACKWARD, ["f3e5", "d6e5"], "c3c4") is None


def test_a_check_in_the_reply_line_drops_the_row() -> None:
    assert created_weakness(BACKWARD, QUIET, "c3c4", ["d8b6"]) is None


def test_a_capture_in_the_reply_line_drops_the_row() -> None:
    reply = ["d8a5", "h2h3", "h7h6", "g1h1"]
    assert created_weakness(BACKWARD, QUIET, "c3c4", reply) == D3
    assert created_weakness(BACKWARD, QUIET, "c3c4", ["d8a5", "h2h3", "a5a2"]) is None


def test_only_the_recapture_on_the_played_square_passes() -> None:
    assert created_weakness(ISOLATED, QUIET, "b3c4", ["d8a5", "a2a3", "a5a3"]) is None


def test_a_weakness_the_reply_line_mends_does_not_count() -> None:
    reply = ["h7h6", "d3d4", "h6h5", "h2h3"]

    assert created_weakness(BACKWARD, QUIET, "c3c4", reply) is None


def test_an_ending_with_few_pieces_drops_the_row() -> None:
    assert created_weakness(ENDING, ["h2h3"], "c3c4") is None


def test_a_loose_piece_before_the_move_drops_the_row() -> None:
    assert created_weakness(LOOSE, ["h2h3"], "c3c4") is None


def test_a_played_move_that_drops_a_guard_drops_the_row() -> None:
    assert created_weakness(GUARD, ["h2h3"], "c3c4") is None


@pytest.mark.parametrize(
    ("best", "played", "reply"),
    [(["h2h3"], "c3c5", []), (["h2h5"], "c3c4", []), (["h2h3"], "c3c4", ["h7h4"])],
)
def test_an_illegal_move_raises(best: list[str], played: str, reply: list[str]) -> None:
    with pytest.raises(ValueError, match="not legal"):
        created_weakness(BACKWARD, best, played, reply)
