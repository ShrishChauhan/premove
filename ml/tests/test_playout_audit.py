"""c9 shape E play-it-out gate: sampling, playouts, the source plies and the gate."""

import random
from typing import Any

import chess
import pytest

from premove_ml.playout_audit import (
    PLIES,
    gate,
    maia_player,
    maia_top,
    play_start,
    playout,
    real_plies,
    sample_move,
    summarize,
)
from premove_ml.slide_audit import Row

KINGS = "4k3/7p/8/8/8/8/7P/4K3 w - - 0 1"
"""Pawns keep the game going: two bare kings are a draw."""
MATE_IN_ONE = "6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1"


def first_move(board: chess.Board) -> chess.Move:
    return min(board.legal_moves, key=lambda m: m.uci())


def test_sample_move_follows_the_odds_on_a_seeded_sampler() -> None:
    odds = {"e2e4": 0.75, "d2d4": 0.25}
    picks = [sample_move(odds, random.Random(n)) for n in range(400)]

    assert 0.65 < picks.count("e2e4") / 400 < 0.85
    assert sample_move(odds, random.Random(3)) == sample_move(odds, random.Random(3))
    assert sample_move({"e1d1": 1.0}, random.Random(0)) == "e1d1"


def test_maia_player_passes_its_own_rating_first() -> None:
    calls: list[tuple[int, int]] = []

    def maia(fen: str, elo_self: int, elo_oppo: int) -> dict[str, float]:
        calls.append((elo_self, elo_oppo))
        return {first_move(chess.Board(fen)).uci(): 1.0}

    move = maia_player(maia, 1800, 1600, random.Random(0))(chess.Board(KINGS))

    assert move.uci() == "e1d1"
    assert calls == [(1800, 1600)]


def test_maia_top_plays_the_most_likely_move_and_breaks_ties_by_uci() -> None:
    calls: list[tuple[int, int]] = []

    def maia(fen: str, elo_self: int, elo_oppo: int) -> dict[str, float]:
        calls.append((elo_self, elo_oppo))
        return {"e1d1": 0.2, "e1f1": 0.4, "e1e2": 0.4}

    top = maia_top(maia, 1400, 1200)

    assert top(chess.Board(KINGS)).uci() == "e1e2"
    assert calls == [(1400, 1200)]


def test_playout_gives_each_side_its_player_and_stops_at_sixteen_plies() -> None:
    seen: list[str] = []

    def mover(board: chess.Board) -> chess.Move:
        seen.append("mover" if board.turn == chess.WHITE else "wrong")
        return first_move(board)

    def partner(board: chess.Board) -> chess.Move:
        seen.append("partner" if board.turn == chess.BLACK else "wrong")
        return first_move(board)

    moves = playout(chess.Board(KINGS), mover, partner)

    assert len(moves) == PLIES
    assert seen == ["mover", "partner"] * (PLIES // 2)


def test_playout_stops_at_mate() -> None:
    def mate(board: chess.Board) -> chess.Move:
        return chess.Move.from_uci("a1a8")

    moves = playout(chess.Board(MATE_IN_ONE), mate, first_move)

    assert [m.uci() for m in moves] == ["a1a8"]


def test_real_plies_reads_the_stretch_with_both_ratings() -> None:
    rows: list[Row] = [
        ("g", 20, "f20", "a2a3", "w", 1250, 0, None, 0, None),
        ("g", 21, "f21", "a7a6", "b", 1290, 0, None, 0, None),
        ("g", 22, "f22", "b2b3", "w", 1250, 0, None, 0, None),
        ("g", 23, "f23", "b7b6", "b", 1290, 0, None, 0, None),
        ("g", 24, "f24", "c2c3", "w", 1250, 0, None, 0, None),
        ("h", 21, "x", "h7h6", "b", 1500, 0, None, 0, None),
    ]

    out = real_plies(rows, "g", 20, 22)

    assert [p["uci"] for p in out] == ["a2a3", "a7a6", "b2b3", "b7b6"]
    assert out[0] == {"fen": "f20", "uci": "a2a3", "elo_self": 1250, "elo_oppo": 1290}
    assert out[1]["elo_self"] == 1290 and out[1]["elo_oppo"] == 1250


def test_play_start_runs_three_arms_and_the_realism_count() -> None:
    def maia(fen: str, elo_self: int, elo_oppo: int) -> dict[str, float]:
        return {first_move(chess.Board(fen)).uci(): 1.0}

    def score(board: chess.Board, color: chess.Color) -> float:
        return 50.0 if board.fen() == KINGS else 40.0

    start: dict[str, Any] = {
        "game_id": "g",
        "band": "1600",
        "rating": 1600,
        "start_fen": KINGS,
        "real": [{"fen": KINGS, "uci": "e1d1", "elo_self": 1650, "elo_oppo": 1700}],
    }

    row = play_start(start, maia, first_move, score, seed=1)

    assert set(row["arms"]) == {"user", "swap", "best"}
    assert row["start_win"] == 50.0
    assert row["arms"]["user"]["change"] == -10.0
    assert row["arms"]["user"]["plies"] == PLIES
    assert row["arms"]["best"]["line"].startswith("1. Kd1")
    assert row["real_hits"] == 1 and row["real_n"] == 1
    assert row["user_vs_best"] == 0.0


def test_play_start_gives_the_strong_side_the_top_move_in_every_arm() -> None:
    def maia(fen: str, elo_self: int, elo_oppo: int) -> dict[str, float]:
        board = chess.Board(fen)
        moves = sorted(m.uci() for m in board.legal_moves)
        if elo_self == 1400:
            return {m: (0.9 if m == moves[-1] else 0.1 / len(moves)) for m in moves}
        return dict.fromkeys(moves, 1.0)

    start: dict[str, Any] = {
        "game_id": "g",
        "band": "1200",
        "rating": 1200,
        "start_fen": KINGS,
        "real": [],
    }
    seen: dict[str, list[str]] = {}

    def score(board: chess.Board, color: chess.Color) -> float:
        return 50.0

    row = play_start(start, maia, first_move, score, seed=1)
    for arm in ("user", "swap", "best"):
        board = chess.Board(KINGS)
        strong = chess.BLACK if arm != "swap" else chess.WHITE
        played = []
        for san in row["arms"][arm]["line"].replace(".", " ").split():
            if san.isdigit():
                continue
            move = board.parse_san(san)
            if board.turn == strong:
                played.append(move.uci())
                top = max(sorted(m.uci() for m in board.legal_moves))
                assert move.uci() == top, (arm, board.fen())
            board.push(move)
        seen[arm] = played

    assert all(len(v) == PLIES // 2 for v in seen.values())


def _row(band: str, user: float, swap: float, best: float) -> dict[str, Any]:
    arms = {"user": {"change": user}, "swap": {"change": swap}, "best": {"change": best}}
    return {"band": band, "arms": arms, "real_hits": 1, "real_n": 2, "user_vs_best": user - best}


def test_summarize_counts_the_strong_side_gain_in_both_arms() -> None:
    out = summarize([_row("1200", -6.0, 4.0, 0.0), _row("1600", -2.0, 8.0, -4.0)])

    assert out["strong_gain"] == pytest.approx(5.0)
    assert out["best_change"] == pytest.approx(-2.0)
    assert out["partner_gain"] == {"all": 4.0, "1200": 6.0, "1600": 2.0}
    assert out["partner_gain_5_share"] == 0.5
    assert out["realism"]["top1"] == 0.5
    assert out["strong_gain_se"] == pytest.approx(0.0)


def test_summarize_reports_the_user_arm_against_the_best_arm() -> None:
    out = summarize([_row("1200", -6.0, 4.0, 0.0), _row("1600", -2.0, 8.0, -4.0)])

    assert out["user_vs_best"] == {"all": -2.0, "1200": -6.0, "1600": 2.0}


def test_gate_passes_at_five_and_holds_at_minus_two() -> None:
    assert gate({"strong_gain": 5.0, "best_change": -2.0})["pass"]
    assert not gate({"strong_gain": 4.9, "best_change": 0.0})["pass"]
    assert not gate({"strong_gain": 9.0, "best_change": -2.1})["pass"]
