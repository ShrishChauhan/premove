"""Tests for even trades and the bishop pair."""

import chess
import pytest

from premove_chess.trades import Trade, pair_change, trades

N, B, R = chess.KNIGHT, chess.BISHOP, chess.ROOK


RUY = "r1bqkbnr/1ppp1ppp/p1n5/1B2p3/4P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 0 4"


def test_an_even_capture_that_can_be_retaken_is_a_trade() -> None:
    board = chess.Board(RUY)
    assert trades(board, board.parse_san("Bxc6")) == [Trade("takes", B, N, chess.C6)]


def test_winning_a_man_or_trading_pawns_is_silent() -> None:
    board = chess.Board("6k1/5ppp/8/8/8/8/6PP/5rK1 w - - 0 1")
    assert trades(board, board.parse_san("Kxf1")) == []
    board = chess.Board("4k3/2p5/3p4/4P3/8/8/8/4K3 w - - 0 1")
    assert trades(board, board.parse_san("exd6")) == []


def test_a_man_attacking_its_own_kind_challenges_it() -> None:
    board = chess.Board("6k1/5p2/4n3/8/8/5N2/5PPP/6K1 w - - 0 1")
    assert Trade("challenges", N, N, chess.E6) in trades(board, board.parse_san("Ng5"))


def test_a_defended_rook_on_the_enemy_file_offers_a_trade() -> None:
    board = chess.Board("2r3k1/5ppp/8/8/8/8/5PPP/R4RK1 w - - 0 1")
    found = trades(board, board.parse_san("Rac1"))
    assert Trade("offers", R, R, chess.C1) in found


def test_a_loose_man_is_not_an_offer() -> None:
    board = chess.Board("2r3k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1")
    assert trades(board, board.parse_san("Rc1")) == []


def test_a_trade_that_was_already_there_is_not_new() -> None:
    board = chess.Board("2r3k1/5ppp/8/8/8/8/2R2PPP/5RK1 w - - 0 1")
    assert trades(board, board.parse_san("Rfc1")) == []
    assert trades(board, board.parse_san("h3")) == []


@pytest.mark.parametrize(
    ("fen", "san", "expected"),
    [
        (RUY, "Bxc6", "gives_our_pair"),
        ("4k1b1/8/4b3/8/3N4/8/8/2B1KB2 w - - 0 1", "Nxe6", "takes_their_pair"),
        ("4k3/8/4n3/8/3N4/8/8/2B1KB2 w - - 0 1", "Nxe6", "only_we_have_pair"),
        ("4k3/8/4n3/8/3N4/8/8/2B1K3 w - - 0 1", "Nxe6", None),
        ("4k3/8/4n3/8/3N4/8/8/2B1KB2 w - - 0 1", "Nf3", None),
    ],
)
def test_pair_change(fen: str, san: str, expected: str | None) -> None:
    board = chess.Board(fen)
    assert pair_change(board, board.parse_san(san)) == expected
