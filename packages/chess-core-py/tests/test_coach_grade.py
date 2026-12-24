"""Tests for the grade wording (c27)."""

import pytest

from premove_chess.coach_grade import grade_text


@pytest.mark.parametrize(
    ("drops", "want"),
    [
        ((0, 4.9), "Nd4 is a good move."),
        ((-3, 0), "Nd4 is a good move."),
        # Near the lower border: the milder class.
        ((5.5, 7), "Nd4 is at worst an inaccuracy."),
        (
            (10.9, 12),
            "Nd4 is at least an inaccuracy. It costs White at least 5 points of win chance.",
        ),
        ((15.5, 30), "Nd4 is at least a mistake. It costs White at least 10 points of win chance."),
        # Clear of both borders: the plain class, and a cost only from 9 points up.
        ((6, 7.9), "Nd4 is an inaccuracy."),
        ((11, 12.9), "Nd4 is a mistake. It costs White at least 5 points of win chance."),
        ((29, 40), "Nd4 is a blunder. It costs White at least 25 points of win chance."),
        ((28.9, 40), "Nd4 is a blunder. It costs White at least 20 points of win chance."),
        # Near the next border: its own class as a floor.
        ((6, 8), "Nd4 is at least an inaccuracy."),
        ((11, 13), "Nd4 is at least a mistake. It costs White at least 5 points of win chance."),
        # The depths give different classes.
        ((4.9, 5), None),
        ((12, 16), None),
    ],
)
def test_grade_text(drops: tuple[float, float], want: str | None) -> None:
    assert grade_text("Nd4", "White", drops) == want
    assert grade_text("Nd4", "White", drops[::-1]) == want


def test_grade_text_names_black() -> None:
    said = grade_text("Nd4", "Black", (30,))
    assert said == "Nd4 is a blunder. It costs Black at least 25 points of win chance."
