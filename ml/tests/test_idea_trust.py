"""The bishop pair rule on a hand-built slide."""

from typing import Any

import chess
import pytest

from premove_ml import pair_trust as pt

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
    assert pt.has_pair(chess.Board(), chess.WHITE)
    assert not pt.has_pair(chess.Board("4k3/8/8/8/8/8/8/2B1KB2 w - - 0 1"), chess.BLACK)
    # c1 and e3 are both dark.
    assert not pt.has_pair(chess.Board("4k3/8/8/8/8/4B3/8/2B1K3 w - - 0 1"), chess.WHITE)


def test_give_up_finds_the_trade() -> None:
    found = pt.give_up(row(5))
    assert found is not None
    assert found[0] == 0
    assert found[1].fen() == chess.Board(SPANISH).fen()
    assert pt.give_up(row(5) | {"line": "Ba4 Be7"}) is None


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
    assert pt.verdict(row(drop, best)) == label


def test_black_lines_use_three_dots() -> None:
    board = chess.Board("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1")
    line = board.variation_san([chess.Move.from_uci(m) for m in ("e7e5", "g1f3")])
    assert line == "1...e5 2. Nf3"
    assert pt.keeps_pair(board, line)


def test_blind_skips_noise_and_caps_the_groups() -> None:
    rows = [row(5)] * 40 + [row(0)] * 40 + [row(5) | {"kept": False}]
    labels = [r["label"] for r in pt.blind(rows)]
    assert (labels.count("shown"), labels.count("decoy")) == (pt.SHOWN, pt.DECOYS)
    assert labels != sorted(labels, reverse=True)


def test_an_even_bishop_trade_is_not_shown() -> None:
    end = chess.Board(row(5)["end_fen"])
    end.remove_piece_at(chess.C8)
    assert pt.verdict(row(5) | {"end_fen": end.fen()}) is None
