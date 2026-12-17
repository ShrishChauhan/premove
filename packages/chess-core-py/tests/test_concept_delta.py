"""Three-board deltas (c11): each input after the played move minus after the best move."""

import pytest

from premove_chess.concept_delta import CONCEPT_INPUTS, INPUTS, delta_row, quiet

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
# White pawns b2, c4, e4 against a d5 pawn. cxd5 leaves b2 isolated. exd5 does not.
TWO_TAKES = "4k3/8/8/3p4/2P1P3/8/1P6/4K3 w - - 0 1"
# The same with colours swapped, Black to move: cxd4 leaves b7 isolated.
TWO_TAKES_BLACK = "4k3/1p6/8/2p1p3/3P4/8/8/4K3 b - - 0 1"
# A black pawn on b4 covers a3. Ra3 hangs the rook. Ra2 does not.
ROOK_NEAR_PAWN = "4k3/8/8/8/1p6/8/8/R5K1 w - - 0 1"
# Ra8 gives check. Ra7 does not.
ROOK_LIFT = "4k3/8/8/8/8/8/8/R5K1 w - - 0 1"
# Ra7 attacks the loose h7 knight. Ra2 attacks nothing.
LOOSE_KNIGHT = "4k3/7n/8/8/8/8/8/R5K1 w - - 0 1"


def concept_part(row: dict[str, float]) -> dict[str, float]:
    return {k: v for k, v in row.items() if k in CONCEPT_INPUTS and v}


def test_the_row_has_every_input_and_nothing_else() -> None:
    row = delta_row(START, "e2e4", "d2d4")

    assert list(row) == list(INPUTS)
    assert len(CONCEPT_INPUTS) == 26


def test_the_best_move_played_gives_zero_deltas() -> None:
    row = delta_row(START, "e2e4", "e2e4")

    assert all(row[k] == 0 for k in INPUTS if k not in ("pieces", "phase"))


def test_levels_come_from_the_board_before_the_move() -> None:
    row = delta_row(START, "e2e4", "d2d4")

    assert (row["pieces"], row["phase"]) == (32, 14)


def test_an_isolated_pawn_counts_for_the_mover() -> None:
    row = delta_row(TWO_TAKES, "c4d5", "e4d5")

    assert concept_part(row) == {"isolated_own": 1}
    assert row["material"] == 0


def test_black_to_move_maps_own_to_black() -> None:
    row = delta_row(TWO_TAKES_BLACK, "c5d4", "e5d4")

    assert concept_part(row) == {"isolated_own": 1}


def test_see_measures_the_material_the_reply_wins() -> None:
    row = delta_row(ROOK_NEAR_PAWN, "a1a3", "a1a2")

    assert row["see"] == 5
    assert row["material"] == 0


def test_check_and_opponent_mobility() -> None:
    row = delta_row(ROOK_LIFT, "a1a8", "a1a7")

    assert row["check"] == 1
    # After Ra8+ the king has d7, e7 and f7. After Ra7 it has d8 and f8.
    assert row["mobility_opp"] == 1
    assert row["king_attackers_opp"] == 0


def test_threats_and_king_attackers() -> None:
    row = delta_row(LOOSE_KNIGHT, "a1a7", "a1a2")

    assert row["threats"] == 1
    assert row["king_attackers_opp"] == 1


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("e2e4 e7e5 g1f3 b8c6", True),
        ("e2e4 d7d5 e4d5", False),
        ("e2e4 f7f6 d1h5", False),
        ("e2e4 d7d5 b1c3 g8f6 e4d5", True),
        ("e2e4", True),
    ],
)
def test_quiet_reads_the_first_four_plies(line: str, expected: bool) -> None:
    assert quiet(START, line.split()) is expected
