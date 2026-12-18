"""The bishop pair and development rules on hand-built slides."""

from typing import Any

import chess
import pytest

from premove_ml import idea_trust as it

SPANISH = "r1bqkb1r/1ppp1ppp/p1n2n2/1B2p3/4P3/5N2/PPPP1PPP/RNBQ1RK1 w kq - 0 5"


def row(drop: float, best: str = "5. Ba4 Be7 6. Re1 b5") -> dict[str, Any]:
    moves = [
        {"drop": drop, "best_line": best},
        {"drop": 0.0, "best_line": "6. d3 Bd6"},
    ]
    line = "Bxc6 dxc6 d3 Bd6"
    end = chess.Board(SPANISH)
    for san in line.split():
        end.push_san(san)
    return {
        "start_fen": SPANISH,
        "end_fen": end.fen(),
        "line": line,
        "moves": moves,
        "kept": True,
    }


def test_pair_needs_both_square_colors() -> None:
    assert it.has_pair(chess.Board(), chess.WHITE)
    assert not it.has_pair(chess.Board("4k3/8/8/8/8/8/8/2B1KB2 w - - 0 1"), chess.BLACK)
    # c1 and e3 are both dark.
    assert not it.has_pair(chess.Board("4k3/8/8/8/8/4B3/8/2B1K3 w - - 0 1"), chess.WHITE)


def test_give_up_finds_the_trade() -> None:
    found = it.give_up(row(5))
    assert found is not None
    assert found[0] == 0
    assert found[1].fen() == chess.Board(SPANISH).fen()
    assert it.give_up(row(5) | {"line": "Ba4 Be7"}) is None


@pytest.mark.parametrize(
    ("drop", "best", "label"),
    [
        (5.0, "5. Ba4 Be7 6. Re1 b5", "shown"),
        (5.0, "5. Bxc6 dxc6 6. d3 Bd6", None),
        (2.0, "5. Ba4 Be7 6. Re1 b5", None),
        (0.4, "5. Ba4 Be7 6. Re1 b5", "decoy"),
    ],
)
def test_the_rule(drop: float, best: str, label: str | None) -> None:
    assert it.pair_verdict(row(drop, best)) == label


def test_black_lines_use_three_dots() -> None:
    board = chess.Board("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1")
    line = board.variation_san([chess.Move.from_uci(m) for m in ("e7e5", "g1f3")])
    assert line == "1...e5 2. Nf3"
    assert it.keeps_pair(board, line)


def test_blind_skips_noise_and_caps_the_groups() -> None:
    rows = [row(5)] * 40 + [row(0)] * 40 + [row(5) | {"kept": False}]
    labels = [r["label"] for r in it.blind(rows, it.pair_verdict, 1)]
    assert (labels.count("shown"), labels.count("decoy")) == (it.SHOWN, it.DECOYS)
    assert labels != sorted(labels, reverse=True)


def test_an_even_bishop_trade_is_not_shown() -> None:
    end = chess.Board(row(5)["end_fen"])
    end.remove_piece_at(chess.C8)
    assert it.pair_verdict(row(5) | {"end_fen": end.fen()}) is None


def slide(line: str, best: list[tuple[float, str]]) -> dict[str, Any]:
    end = chess.Board()
    for san in line.split():
        end.push_san(san)
    moves = [{"drop": d, "best_line": b} for d, b in best]
    return {"start_fen": chess.STARTING_FEN, "end_fen": end.fen(), "line": line, "moves": moves}


LAZY = "a3 Nf6 h3 Nc6 c3 e5"


def test_castling_and_first_minor_moves_develop() -> None:
    board = chess.Board()
    assert it.develops(board, board.parse_san("Nf3"))
    assert not it.develops(board, board.parse_san("e4"))
    castle = chess.Board(SPANISH.replace("RNBQ1RK1 w kq", "RNBQK2R w KQkq"))
    assert it.develops(castle, castle.parse_san("O-O"))


def test_wasted_moves_need_a_cost_and_a_developing_line() -> None:
    develop = "1. Nf3 d5 2. d4 Nf6"
    assert it.wasted(slide(LAZY, [(4, develop), (4, "2. Nf3 d5"), (4, "3. e4 e5")])) == 2
    assert it.wasted(slide(LAZY, [(1, develop), (4, "2. Nf3 d5"), (4, "3. e4 e5")])) == 1
    # The reply develops, not the mover.
    assert not it.line_develops(chess.Board(), "1. e4 Nf6 2. e5")


def test_the_development_rule() -> None:
    costly = [(4.0, "1. Nf3 d5"), (4.0, "2. Nf3 d5"), (0.0, "3. e4 e5")]
    cheap = [(0.0, b) for _, b in costly]
    assert it.development_verdict(slide(LAZY, costly)) == "shown"
    # Behind, but no costly waste: neither group.
    assert it.development_verdict(slide(LAZY, cheap)) is None
    assert it.development_verdict(slide("e4 e5 d4 d5 c4 c5", cheap)) == "decoy"
