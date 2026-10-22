import pytest

from premove_chess import Cp, Mate, mover_drop, win_chance

# Only the side-to-move field of a FEN matters here.
WHITE_FEN = "8/8/8/8/8/8/8/8 w - - 0 1"
BLACK_FEN = "8/8/8/8/8/8/8/8 b - - 0 1"


class TestWinChance:
    def test_is_50_at_0_cp(self) -> None:
        assert win_chance(Cp(0), "white") == 50

    def test_is_symmetric_around_50(self) -> None:
        assert win_chance(Cp(300), "white") == pytest.approx(75.11, abs=0.05)
        assert win_chance(Cp(-300), "white") == pytest.approx(24.89, abs=0.05)

    def test_clamps_evals_at_1000_cp(self) -> None:
        assert win_chance(Cp(5000), "white") == win_chance(Cp(1000), "white")
        assert win_chance(Cp(-5000), "black") == win_chance(Cp(-1000), "black")

    def test_gives_100_and_0_for_mates(self) -> None:
        assert win_chance(Mate(3), "black") == 100
        assert win_chance(Mate(-3), "white") == 0

    def test_resolves_mate_0_with_the_side_to_move(self) -> None:
        assert win_chance(Mate(0), "white") == 0
        assert win_chance(Mate(0), "black") == 100


class TestMoverDrop:
    def test_is_positive_when_a_white_move_loses_win_chance(self) -> None:
        assert mover_drop(WHITE_FEN, Cp(0), Cp(-300)) == pytest.approx(25.11, abs=0.05)

    def test_is_positive_when_a_black_move_loses_win_chance(self) -> None:
        assert mover_drop(BLACK_FEN, Cp(0), Cp(300)) == pytest.approx(25.11, abs=0.05)

    def test_is_negative_when_the_move_gains(self) -> None:
        assert mover_drop(WHITE_FEN, Cp(0), Cp(100)) < 0

    def test_is_0_when_white_mates(self) -> None:
        assert mover_drop(WHITE_FEN, Mate(1), Mate(0)) == 0

    def test_is_0_when_black_mates(self) -> None:
        assert mover_drop(BLACK_FEN, Mate(-1), Mate(0)) == 0

    def test_reaches_the_lichess_error_levels_at_the_expected_evals(self) -> None:
        def drop(after: int) -> float:
            return mover_drop(WHITE_FEN, Cp(0), Cp(after))

        assert 5 <= drop(-80) < 10
        assert 10 <= drop(-140) < 15
        assert drop(-250) >= 15
