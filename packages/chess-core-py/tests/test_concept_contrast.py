"""The G6 contrast rule: the best move takes an outpost that the played move does not."""

import chess
import pytest

from premove_chess.concept_contrast import MissedOutpost, missed_outpost

# White to move. Nf4-d5 lands on an outpost: the e4 pawn guards it and no Black pawn can
# ever attack it. The b4 knight can jump there too.
KNIGHTS = "3q2k1/pp3ppp/3p4/8/1N2PN2/8/PP3PPP/3Q2K1 w - - 0 1"
# White to move. Bc4-d5 puts a light bishop on the same outpost.
BISHOP = "3q2k1/pp3ppp/3p4/8/2B1P3/8/PP3PPP/3Q2K1 w - - 0 1"
# White to move. Nb3-a5 lands on a rim outpost.
RIM = "3q2k1/2p2ppp/3p4/8/1P6/1N6/P4PPP/3Q2K1 w - - 0 1"
# KNIGHTS with the queens off: an ending with few pieces.
ENDING = "6k1/pp3ppp/3p4/8/1N2PN2/8/PP3PPP/6K1 w - - 0 1"
# KNIGHTS with the g-pawn on g5: it attacks the f4 knight.
ATTACKED = "3q2k1/pp3p1p/3p4/6p1/1N2PN2/8/PP3PPP/3Q2K1 w - - 0 1"

D5 = MissedOutpost(chess.D5, chess.KNIGHT, chess.WHITE)


def test_a_quiet_knight_jump_to_an_outpost_is_missed() -> None:
    assert missed_outpost(KNIGHTS, ["f4d5", "a7a6"], "h2h3") == D5


def test_a_bishop_on_an_outpost_counts() -> None:
    assert missed_outpost(BISHOP, ["c4d5"], "h2h3") == MissedOutpost(
        chess.D5, chess.BISHOP, chess.WHITE
    )


def test_the_same_move_misses_nothing() -> None:
    assert missed_outpost(KNIGHTS, ["f4d5"], "f4d5") is None


def test_a_played_move_onto_an_outpost_misses_nothing() -> None:
    assert missed_outpost(KNIGHTS, ["f4d5"], "b4d5") is None


def test_a_best_move_off_any_outpost_misses_nothing() -> None:
    assert missed_outpost(KNIGHTS, ["h2h3"], "f4d5") is None


def test_a_rim_outpost_does_not_count() -> None:
    assert missed_outpost(RIM, ["b3a5"], "h2h3") is None


@pytest.mark.parametrize(
    "line",
    [
        ["f4d5", "b7b6", "d5b6"],  # The third ply captures.
        ["f4d5", "h7h6", "d5e7"],  # The third ply gives check.
    ],
)
def test_a_capture_or_check_in_the_best_line_is_a_bigger_story(line: list[str]) -> None:
    assert missed_outpost(KNIGHTS, line, "h2h3") is None


def test_a_capture_after_four_plies_still_counts() -> None:
    line = ["f4d5", "h7h6", "h2h3", "a7a6", "d5b6"]

    assert missed_outpost(KNIGHTS, line, "g2g3") == D5


def test_the_rule_holds_for_black() -> None:
    board = chess.Board(KNIGHTS).mirror()

    found = missed_outpost(board.fen(), ["f5d4"], "h7h6")

    assert found == MissedOutpost(chess.D4, chess.KNIGHT, chess.BLACK)


def test_an_ending_with_few_pieces_misses_nothing() -> None:
    assert missed_outpost(ENDING, ["f4d5"], "h2h3") is None


def test_saving_an_attacked_piece_is_a_bigger_story() -> None:
    assert missed_outpost(ATTACKED, ["f4d5"], "h2h3") is None


def test_a_played_move_that_hangs_a_piece_is_a_bigger_story() -> None:
    # The b7 pawn takes the knight on c6.
    assert missed_outpost(KNIGHTS, ["f4d5"], "b4c6") is None


def test_an_empty_best_line_misses_nothing() -> None:
    assert missed_outpost(KNIGHTS, [], "h2h3") is None


def test_an_illegal_move_raises() -> None:
    with pytest.raises(ValueError):
        missed_outpost(KNIGHTS, ["f4d5"], "e4e6")


def test_an_outpost_piece_that_leaves_within_four_plies_misses_nothing() -> None:
    assert missed_outpost(KNIGHTS, ["f4d5", "h7h6", "d5e3", "a7a6"], "h2h3") is None


def test_an_outpost_piece_that_leaves_after_four_plies_still_counts() -> None:
    line = ["f4d5", "h7h6", "h2h3", "a7a6", "d5e3"]

    assert missed_outpost(KNIGHTS, line, "g2g3") == D5


def test_a_capture_in_the_reply_line_is_a_bigger_story() -> None:
    # After h2h3, the fourth reply ply b4xa6 takes a pawn.
    reply = ["h7h6", "g2g3", "a7a6", "b4a6"]

    assert missed_outpost(KNIGHTS, ["f4d5"], "h2h3", reply) is None


def test_a_capture_after_four_reply_plies_still_counts() -> None:
    reply = ["h7h6", "g2g3", "a7a6", "g3g4", "b4a6"]

    assert missed_outpost(KNIGHTS, ["f4d5"], "h2h3", reply) == D5


def test_an_illegal_reply_move_raises() -> None:
    with pytest.raises(ValueError):
        missed_outpost(KNIGHTS, ["f4d5"], "h2h3", ["h7h5", "h3h4", "h5h4"])
