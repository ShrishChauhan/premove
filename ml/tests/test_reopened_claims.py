"""The checks of the ideas brought back in c22."""

import chess
import pytest

from premove_chess.types import Cp
from premove_ml.coach_claims import Claim, verify

SPANISH = "r1bqkbnr/1ppp1ppp/p1n5/1B2p3/4P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 0 4"
LEVER = "4k3/8/4p3/3p4/8/2P5/8/2R1K3 w - - 0 1"
QUEENS = "3qk3/8/8/8/8/8/8/3QK3 w - - 0 1"


class Line:
    """The same line after every move."""

    def __init__(self, line: list[str]) -> None:
        self.line = line

    def analyse(self, fen: str) -> tuple[Cp, list[str]]:
        return Cp(0), self.line


@pytest.mark.parametrize(
    ("fen", "san", "fields", "expected"),
    [
        (SPANISH, "Bxc6", {"purpose": "doubles", "file": "c"}, "correct"),
        (SPANISH, "Bxc6", {"purpose": "doubles", "file": "b"}, "incorrect"),
        (SPANISH, "Ba4", {"purpose": "doubles", "file": "c"}, "incorrect"),
        (SPANISH, "Ba4", {"purpose": "own_doubled", "file": "c"}, "incorrect"),
        (QUEENS, "Qe2+", {"purpose": "avoids_trade", "target": "d8"}, "correct"),
        (QUEENS, "Qd2", {"purpose": "avoids_trade", "target": "d8"}, "incorrect"),
        (LEVER, "c4", {"purpose": "opens_file", "file": "c"}, "correct"),
        (LEVER, "c4", {"purpose": "opens_file", "file": "e"}, "incorrect"),
        (LEVER, "Rc2", {"purpose": "regroups"}, "incorrect"),
    ],
)
def test_reopened_claims(fen: str, san: str, fields: dict[str, str], expected: str) -> None:
    uci = chess.Board(fen).parse_san(san).uci()
    line = ["e8d7", "c4d5", "e6d5"] if san == "c4" else []
    assert verify(Claim(1, "purpose", fields), fen, uci, Line(line)) == expected
