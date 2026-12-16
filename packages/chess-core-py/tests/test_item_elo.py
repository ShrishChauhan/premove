import math

import pytest

from premove_chess.item_elo import (
    K_ITEM,
    K_USER,
    LOGIT_POINTS,
    Rating,
    expected,
    step,
    update,
)


class TestExpected:
    def test_is_half_at_equal_ratings(self) -> None:
        assert expected(1500, 1500) == 0.5

    def test_is_about_85_percent_301_points_above(self) -> None:
        assert expected(1801, 1500) == pytest.approx(0.85, abs=0.001)

    def test_matches_the_logistic_of_the_gap_in_logits(self) -> None:
        gap = 120.0
        assert expected(gap, 0) == pytest.approx(1 / (1 + math.exp(-gap / LOGIT_POINTS)))


class TestStep:
    def test_is_k_with_no_attempts(self) -> None:
        assert step(30, 0) == 30

    def test_shrinks_with_attempts(self) -> None:
        assert step(30, 20) == pytest.approx(15)

    def test_k_user_is_0_2_logit_in_points(self) -> None:
        assert pytest.approx(34.74, abs=0.01) == K_USER
        assert pytest.approx(K_USER / 2) == K_ITEM


class TestUpdate:
    def test_a_solve_raises_the_user_and_lowers_the_item(self) -> None:
        user, item = update(Rating(1500), Rating(1500), solved=True, k_user=20, k_item=20)

        assert user == Rating(1510, 1)
        assert item == Rating(1490, 1)

    def test_a_miss_lowers_the_user_and_raises_the_item(self) -> None:
        user, item = update(Rating(1500), Rating(1500), solved=False, k_user=20, k_item=20)

        assert user == Rating(1490, 1)
        assert item == Rating(1510, 1)

    def test_each_side_uses_its_own_count(self) -> None:
        user, item = update(Rating(1500, 20), Rating(1500), solved=True, k_user=20, k_item=20)

        assert user.value == pytest.approx(1505)
        assert item.value == pytest.approx(1490)

    def test_k_zero_keeps_the_item(self) -> None:
        _, item = update(Rating(1500), Rating(1700, 3), solved=True, k_item=0)

        assert item == Rating(1700, 4)

    def test_a_sure_solve_moves_little(self) -> None:
        user, _ = update(Rating(2500), Rating(1000), solved=True)

        assert 0 < user.value - 2500 < 0.1

    def test_defaults_use_the_h1_steps(self) -> None:
        user, item = update(Rating(0), Rating(0), solved=True)

        assert user.value == pytest.approx(K_USER / 2)
        assert item.value == pytest.approx(-K_ITEM / 2)
