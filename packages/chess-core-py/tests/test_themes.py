"""Rule tests on hand-built positions. No real puzzle rows. White is the solver unless noted."""

import chess
import pytest

from premove_chess.themes import (
    PIECES_THAT_HANG,
    RULES_VERSION,
    THEMES,
    Theme,
    _hanging_pieces,
    _is_hanging,
    tag_line,
    tag_puzzle,
)


def tags(fen: str, line: str) -> frozenset[Theme]:
    return tag_line(chess.Board(fen), line.split())


# (case, FEN with the solver to move, solution line, the theme under test, expected)
CASES: list[tuple[str, str, str, Theme, bool]] = [
    # Rook mate on the 8th rank behind three pawns.
    ("back-rank rook mate", "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1", "a1a8", "backRankMate", True),
    # Queen mate on the h-file, kings side by side. Not on a back rank.
    ("queen mate on the edge", "8/Q7/8/5K1k/8/8/8/8 w - - 0 1", "a7h7", "backRankMate", False),
    ("queen mate on the edge", "8/Q7/8/5K1k/8/8/8/8 w - - 0 1", "a7h7", "mateIn1", True),
    ("queen mate on the edge", "8/Q7/8/5K1k/8/8/8/8 w - - 0 1", "a7h7", "mateIn2", False),
    # Rook ladder: Ra7 cuts the 7th rank, Rb8 mates. The king has no own piece in front.
    ("rook ladder", "4k3/8/8/8/8/8/R7/1R4K1 w - - 0 1", "a2a7 e8f8 b1b8", "mateIn2", True),
    ("rook ladder", "4k3/8/8/8/8/8/R7/1R4K1 w - - 0 1", "a2a7 e8f8 b1b8", "mateIn1", False),
    ("rook ladder", "4k3/8/8/8/8/8/R7/1R4K1 w - - 0 1", "a2a7 e8f8 b1b8", "backRankMate", False),
    # Nf6 checks with the knight and uncovers the rook on the e-file.
    ("knight and rook check", "4k3/8/8/8/4N3/8/8/4R1K1 w - - 0 1", "e4f6", "doubleCheck", True),
    (
        "knight and rook check",
        "4k3/8/8/8/4N3/8/8/4R1K1 w - - 0 1",
        "e4f6",
        "discoveredAttack",
        True,
    ),
    ("single rook check", "4k3/8/8/8/8/8/8/R5K1 w - - 0 1", "a1a8", "doubleCheck", False),
    # The knight leaves g2 and the h1 bishop now hits the queen on d5, then takes it.
    (
        "bishop uncovered",
        "4k3/8/8/3q4/8/8/6N1/K6B w - - 0 1",
        "g2h4 e8e7 h1d5",
        "discoveredAttack",
        True,
    ),
    # Same, but a pawn on f3 still blocks the bishop.
    (
        "bishop still blocked",
        "4k3/8/8/3q4/8/5P2/6N1/K6B w - - 0 1",
        "g2h4",
        "discoveredAttack",
        False,
    ),
    # Nc7+ hits the king and the a8 rook, then takes the rook.
    ("knight fork", "r3k3/8/8/1N6/8/8/8/4K3 w - - 0 1", "b5c7 e8e7 c7a8", "fork", True),
    # Nd5 hits two pawns, both defended by the king.
    ("knight on two defended pawns", "3k4/2p1p3/8/8/8/4N3/8/4K3 w - - 0 1", "e3d5", "fork", False),
    # Bb5 pins the c6 knight to the king, then takes it.
    ("bishop pin", "4k3/7p/2n5/8/8/8/8/4KB2 w - - 0 1", "f1b5 h7h6 b5c6", "pin", True),
    ("bishop pin", "4k3/7p/2n5/8/8/8/8/4KB2 w - - 0 1", "f1b5 h7h6 b5c6", "trappedPiece", False),
    ("pin never cashed", "4k3/7p/2n5/8/8/8/8/4KB2 w - - 0 1", "f1b5 h7h6 e1e2", "pin", False),
    # Re1+ skewers the king to the queen on e8.
    ("rook skewer", "4q3/8/8/4k3/8/8/8/R5K1 w - - 0 1", "a1e1 e5d5 e1e8", "skewer", True),
    ("rook skewer", "4q3/8/8/4k3/8/8/8/R5K1 w - - 0 1", "a1e1 e5d5 e1e8", "fork", False),
    ("skewer not cashed", "4q3/8/8/4k3/8/8/8/R5K1 w - - 0 1", "a1e1 e5d5 g1g2", "skewer", False),
    # Rh1 attacks the a1 knight. b3 is covered by the a2 pawn, c2 by the king. Then Rxa1.
    ("knight trapped", "8/7R/4k3/8/8/3K4/P7/n7 w - - 0 1", "h7h1 e6e5 h1a1", "trappedPiece", True),
    # Without the a2 pawn the knight can escape to b3.
    (
        "knight can escape",
        "8/7R/4k3/8/8/3K4/8/n7 w - - 0 1",
        "h7h1 e6e5 h1a1",
        "trappedPiece",
        False,
    ),
]


@pytest.mark.parametrize(("case", "fen", "line", "theme", "expected"), CASES)
def test_rule(case: str, fen: str, line: str, theme: Theme, expected: bool) -> None:
    assert (theme in tags(fen, line)) is expected, case


def test_every_theme_has_a_positive_and_a_negative_case() -> None:
    for theme in THEMES:
        found = {expected for _, _, _, t, expected in CASES if t == theme}
        if theme != "hangingPiece":  # Covered by the board convention tests below.
            assert found == {True, False}, theme


def test_mate_in_1_and_mate_in_2_never_together() -> None:
    for _, fen, line, _, _ in CASES:
        found = tags(fen, line)
        assert not {"mateIn1", "mateIn2"} <= found


def test_quiet_line_has_no_theme() -> None:
    assert tag_line(chess.Board(), ["e2e4", "e7e5", "g1f3"]) == frozenset()


def test_tag_line_leaves_the_board_unchanged() -> None:
    board = chess.Board()
    tag_line(board, ["e2e4"])
    assert board == chess.Board()


# Board convention: rules run on the position after Moves[0], with the solver to move.
# White plays Moves[0] here, Black solves.


def test_piece_left_hanging_by_the_setup_move() -> None:
    # The rook is safe on h5 in the raw FEN. Rd5 puts it where the knight takes it for free.
    fen = "4k3/8/8/7R/8/2n5/8/4K3 w - - 0 1"
    assert "hangingPiece" in tag_puzzle(fen, "h5d5 c3d5")


def test_piece_defended_by_the_setup_move_is_not_hanging() -> None:
    # The d5 bishop hangs in the raw FEN. e4 defends it before Black takes.
    fen = "4k3/8/8/3B4/8/2n5/4P3/4K3 w - - 0 1"
    assert "hangingPiece" not in tag_puzzle(fen, "e2e4 c3d5")


def test_tag_puzzle_equals_tag_line_after_the_setup_move() -> None:
    fen = "4k3/8/8/7R/8/2n5/8/4K3 w - - 0 1"
    board = chess.Board(fen)
    board.push_uci("h5d5")
    assert tag_puzzle(fen, "h5d5 c3d5") == tag_line(board, ["c3d5"])
    assert tag_puzzle(fen, ["h5d5", "c3d5"]) == tag_puzzle(fen, "h5d5 c3d5")


def test_illegal_move_names_the_ply_and_no_fen() -> None:
    with pytest.raises(ValueError, match="illegal move at ply 2") as info:
        tag_line(chess.Board(), ["e2e4", "e7e4"])
    assert "rnbqkbnr" not in str(info.value)


def test_bad_uci_and_bad_fen_hold_no_position() -> None:
    with pytest.raises(ValueError, match="illegal move at ply 1"):
        tag_puzzle(chess.STARTING_FEN, "zz")
    with pytest.raises(ValueError) as info:
        tag_puzzle("not a fen/8/8", "e2e4")
    assert "not a fen" not in str(info.value)


def test_rules_version_is_v2() -> None:
    assert RULES_VERSION == "v2"


@pytest.mark.parametrize("fen", sorted({fen for _, fen, _, _, _ in CASES}))
def test_shared_hanging_pieces_match_the_single_square_check(fen: str) -> None:
    # Rules v2 take the hanging list from premove_chess. It must agree with the
    # single-square check that trappedPiece still uses for escape squares.
    board = chess.Board(fen)
    for move in [None, *board.legal_moves]:
        after = board.copy(stack=False)
        if move is not None:
            after.push(move)
        for color in chess.COLORS:
            expected = {
                s for t in PIECES_THAT_HANG for s in after.pieces(t, color) if _is_hanging(after, s)
            }
            assert _hanging_pieces(after, color) == expected
