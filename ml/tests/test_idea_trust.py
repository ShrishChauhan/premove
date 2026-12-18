"""Shown and decoy labels of the trust check. The rules have tests in chess-core-py."""

from typing import Any

import chess
import pytest

from premove_ml import idea_trust as it

SPANISH = "r1bqkb1r/1ppp1ppp/p1n2n2/1B2p3/4P3/5N2/PPPP1PPP/RNBQ1RK1 w kq - 0 5"


def slide(start: str, line: str, best: list[tuple[float, str]]) -> dict[str, Any]:
    end = chess.Board(start)
    for san in line.split():
        end.push_san(san)
    moves = [{"drop": d, "best_line": b} for d, b in best]
    return {
        "start_fen": start,
        "end_fen": end.fen(),
        "line": line,
        "moves": moves,
        "kept": True,
    }


def pair_row(drop: float) -> dict[str, Any]:
    best = [(drop, "5. Ba4 Be7 6. Re1 b5"), (0.0, "6. d3 Bd6")]
    return slide(SPANISH, "Bxc6 dxc6 d3 Bd6", best)


@pytest.mark.parametrize(("drop", "label"), [(5.0, "shown"), (2.0, None), (0.4, "decoy")])
def test_pair_labels(drop: float, label: str | None) -> None:
    assert it.pair_verdict(pair_row(drop)) == label


def test_black_lines_use_three_dots() -> None:
    start = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"
    moves = it.own_moves(slide(start, "a6 d4", [(0.0, "1...e5 2. Nf3")]))
    assert (moves[0].uci, moves[0].line) == ("a7a6", ("e7e5", "g1f3"))


def test_development_labels() -> None:
    lazy = "a3 Nf6 h3 Nc6 c3 e5"
    costly = [(4.0, "1. Nf3 d5"), (4.0, "2. Nf3 d5"), (0.0, "3. Nf3 a6")]
    cheap = [(0.0, b) for _, b in costly]
    assert it.development_verdict(slide(chess.STARTING_FEN, lazy, costly)) == "shown"
    # Behind, but no costly waste: neither group.
    assert it.development_verdict(slide(chess.STARTING_FEN, lazy, cheap)) is None
    level = slide(chess.STARTING_FEN, "e4 e5 d4 d5 c4 c5", cheap)
    assert it.development_verdict(level) == "decoy"


def test_blind_skips_noise_and_caps_the_groups() -> None:
    rows = [pair_row(5)] * 40 + [pair_row(0)] * 40 + [pair_row(5) | {"kept": False}]
    labels = [r["label"] for r in it.blind(rows, it.pair_verdict, 1)]
    assert (labels.count("shown"), labels.count("decoy")) == (it.SHOWN, it.DECOYS)
    assert labels != sorted(labels, reverse=True)
