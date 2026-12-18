from pathlib import Path
from typing import Any

import chess
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from premove_ml.sibling_embeddings import (
    Pool,
    build_inputs,
    chesslm_planes,
    fallback_stats,
    held_out_bit,
    motif_set,
    outside_set,
    paired_bootstrap,
    precision_at_k,
    rank_cosine,
    rank_fallback,
    rank_keys,
    verdict,
)


def _row(**kw: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "rating": 1500,
        "phase": "middlegame",
        "material": "QRvQR",
        "themes": ("fork",),
        "structures": (),
        "lichess": ["fork"],
    }
    return row | kw


# Labels


def test_motif_set_keeps_motifs_and_drops_generic_themes() -> None:
    themes = ["fork", "short", "mateIn2", "crushing", "deflection", "middlegame", "master"]
    assert motif_set(themes) == {"fork", "deflection"}


def test_outside_set_drops_the_detector_themes() -> None:
    assert outside_set(["fork", "pin", "deflection", "backRankMate", "short"]) == {"deflection"}


# ChessLM input


def test_chesslm_planes_signs_pieces_by_colour_and_reads_the_turn() -> None:
    board = chess.Board()
    planes, turn = chesslm_planes(board)
    assert planes.shape == (64,)
    assert (planes[chess.A1], planes[chess.E1], planes[chess.B1]) == (4, 6, 2)
    assert (planes[chess.A8], planes[chess.E8], planes[chess.D7]) == (-4, -6, -1)
    assert planes[chess.E4] == 0 and turn == 0
    board.push_uci("e2e4")
    planes, turn = chesslm_planes(board)
    assert planes[chess.E4] == 1 and planes[chess.E2] == 0 and turn == 1


# Ranking


def _pool() -> Pool:
    return Pool.from_rows(
        [
            _row(),  # 0: the seed
            _row(themes=("fork",), material="QRvQR", rating=1550),  # 1: score 2 + 1
            _row(themes=("fork", "pin"), material="QRvQR", rating=1500),  # 2: score 1
            _row(themes=("fork",), material="RvR", rating=1510),  # 3: score 2
            _row(themes=("pin",), rating=1500),  # 4: no shared theme
            _row(phase="endgame", rating=1500),  # 5: other phase
            _row(rating=1701),  # 6: outside the window
            _row(themes=("fork",), material="QRvQR", rating=1450),  # 7: score 3, ties with 1
        ]
    )


def test_rank_keys_filters_and_orders_by_score_distance_then_index() -> None:
    assert rank_keys(_pool(), 0, 10).tolist() == [1, 7, 3, 2]


def test_rank_keys_breaks_score_ties_by_cosine_when_given() -> None:
    sim = np.array([1.0, 0.1, 0.0, 0.0, 0.0, 0.0, 0.0, 0.9])
    assert rank_keys(_pool(), 0, 10, sim).tolist() == [7, 1, 3, 2]


def test_rank_keys_returns_nothing_for_a_seed_without_themes() -> None:
    pool = Pool.from_rows([_row(themes=()), _row()])
    assert rank_keys(pool, 0, 10).tolist() == []


def test_rank_cosine_keeps_the_window_and_drops_the_seed() -> None:
    sim = np.array([1.0, 0.2, 0.5, 0.5, 0.9, 0.1, 0.99, 0.3])
    assert rank_cosine(_pool(), 0, 3, sim).tolist() == [4, 2, 3]


# Fallback for seeds with no detector theme (c9)


def _motif_pool() -> Pool:
    quiet = ("deflection", "quietMove")
    return Pool.from_rows(
        [
            _row(themes=(), lichess=quiet),  # 0: the seed
            _row(themes=(), lichess=["deflection"]),  # 1: shares one motif, score 1
            _row(themes=(), lichess=quiet, material="RvR"),  # 2: same motifs, score 2
            _row(themes=("fork",), lichess=quiet),  # 3: same motifs and material, score 3
            _row(themes=(), lichess=["promotion"]),  # 4: no shared motif
            _row(themes=(), lichess=quiet, phase="endgame"),  # 5: other phase
            _row(themes=(), lichess=quiet, rating=1800),  # 6: outside the window
            _row(themes=(), lichess=["quietMove"]),  # 7: shares the other motif, score 1
        ]
    )


def test_rank_fallback_shares_a_motif_and_keeps_the_key_order() -> None:
    sim = np.array([1.0, 0.2, 0.0, 0.0, 0.9, 0.9, 0.9, 0.3])
    assert rank_fallback(_motif_pool(), 0, 10, sim).tolist() == [3, 2, 7, 1]


def test_rank_fallback_never_uses_a_hidden_motif() -> None:
    pool = _motif_pool()
    quiet_move = int(pool.motifs[7])
    got = rank_fallback(pool, 0, 10, np.zeros(8), quiet_move)
    # 7 shares only the hidden motif. 1 lacks it and still ranks level with 3, which has it.
    assert got.tolist() == [1, 3, 2]


def test_held_out_bit_needs_two_motifs_and_is_fixed() -> None:
    assert held_out_bit("a", 0b100) is None and held_out_bit("a", 0) is None
    assert held_out_bit("a", 0b101) in (0b001, 0b100)
    assert held_out_bit("a", 0b101) == held_out_bit("a", 0b101)
    assert {held_out_bit(str(i), 0b101) for i in range(20)} == {0b001, 0b100}


def test_fallback_stats_scores_only_the_hidden_motif() -> None:
    pool = _motif_pool()
    report, lists = fallback_stats(pool, [str(i) for i in range(8)], [0, 1], np.eye(8))
    assert report["seeds"] == 2 and report["hidden_seeds"] == 1
    assert report["pool_under_k"] == 2
    # Both same-motif siblings carry the hidden motif, whichever bit it is.
    assert report["hidden_p10"]["fallback"] == 0.2
    assert lists["fallback"][0].tolist()[:2] == [3, 2]


# Metric


def test_precision_at_k_counts_shared_label_bits_over_k() -> None:
    masks = np.array([0b011, 0b001, 0b100, 0b010], dtype=np.uint64)
    lists = [np.array([1, 2, 3]), np.array([0])]
    got = precision_at_k(lists, [0, 1], masks, 4)
    assert got.tolist() == [0.5, 0.25]


def test_paired_bootstrap_is_zero_on_equal_arms_and_positive_on_a_clear_gain() -> None:
    a = np.linspace(0, 1, 200)
    assert paired_bootstrap(a, a) == (0.0, 0.0, 0.0)
    diff, low, high = paired_bootstrap(a + 0.1, a)
    assert diff == pytest.approx(0.1) and 0 < low <= high


# Decision rule


def _arm(motif: float, low: float, outside: float, out_low: float, board: float) -> dict[str, Any]:
    return {
        "motif": motif,
        "motif_diff_low": low,
        "outside": outside,
        "outside_diff_low": out_low,
        "board": board,
    }


def test_verdict_keeps_the_keys_when_no_challenger_clears_the_bar() -> None:
    arms = {"keys": _arm(0.6, 0, 0.3, 0, 0.8), "maia": _arm(0.63, 0.01, 0.33, 0.02, 0.9)}
    assert verdict(arms)["winner"] == "keys"


def test_verdict_names_a_challenger_that_passes_every_rule() -> None:
    arms = {
        "keys": _arm(0.6, 0, 0.3, 0, 0.8),
        "maia": _arm(0.7, 0.05, 0.35, 0.01, 0.85),
        "chesslm": _arm(0.66, -0.01, 0.33, 0.01, 0.9),
    }
    got = verdict(arms)
    assert got["winner"] == "maia"
    assert got["passes"]["maia"] and not got["passes"]["chesslm"]


def test_verdict_accepts_an_outside_label_gain_with_a_small_motif_loss() -> None:
    arms = {"keys": _arm(0.6, 0, 0.3, 0, 0.8), "chesslm": _arm(0.59, -0.03, 0.36, 0.02, 0.8)}
    assert verdict(arms)["winner"] == "chesslm"


def test_verdict_refuses_a_challenger_that_loses_the_board_read() -> None:
    arms = {"keys": _arm(0.6, 0, 0.3, 0, 0.8), "maia": _arm(0.7, 0.05, 0.35, 0.01, 0.75)}
    assert verdict(arms)["winner"] == "keys"


def test_verdict_waits_for_the_board_read() -> None:
    arms = {"keys": _arm(0.6, 0, 0.3, 0, 0.8), "maia": _arm(0.7, 0.05, 0.35, 0.01, 0.9)}
    arms["maia"]["board"] = None
    assert verdict(arms)["winner"] is None


# Inputs


def test_build_inputs_filters_like_the_catalog_and_orders_by_md5(tmp_path: Path) -> None:
    table = tmp_path / "puzzle_table.parquet"
    ids = ["a", "b", "c", "d"]
    pq.write_table(
        pa.table(
            {
                "puzzle_id": ids,
                "fen": ["f"] * 4,
                "moves": ["e2e4 e7e5"] * 4,
                "rating": [1500] * 4,
                "rating_deviation": [70, 70, 90, 70],
                "popularity": [95, 95, 95, 80],
                "nb_plays": [600, 600, 600, 600],
                "themes": [["fork"]] * 4,
                "opening_tags": [[]] * 4,
            }
        ),
        table,
    )
    out = tmp_path / "out"
    assert build_inputs(table, out, 10, skip=0) == 2
    got = pq.read_table(out / "h6-puzzles.parquet").to_pylist()
    assert sorted(r["puzzle_id"] for r in got) == ["a", "b"]
    assert set(got[0]) == {"puzzle_id", "fen", "moves", "rating", "themes"}
    assert build_inputs(table, out, 10, skip=1) == 1
