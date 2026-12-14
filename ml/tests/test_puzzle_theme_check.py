"""Tests for the puzzle theme check (G6b): solver moves, facts, map, agreement, draw."""

from pathlib import Path

import chess
import duckdb

from premove_ml.puzzle_theme_check import (
    KINDS,
    STRATA,
    agreement,
    draw,
    move_facts,
    pick_reads,
    puzzle_facts,
    solver_moves,
    tags,
)

FORK_FEN = "r3k3/7p/8/1N6/8/8/8/4K3 b - - 0 1"
FORK_MOVES = "h7h6 b5c7 e8d7 c7a8"
HANG_FEN = "4k3/7p/8/8/8/2n5/8/2R1K3 b - - 0 1"
HANG_MOVES = "h7h6 c1c3 e8d7 c3c7"
CHECK_FORK_FEN = "7k/6p1/8/8/8/8/2r5/5QK1 b - - 0 1"
CHECK_FORK_MOVES = "h8h7 f1f5"
USED_PIN_FEN = "4k3/7p/2n5/1B6/3P4/8/8/4K3 b - - 0 1"
USED_PIN_MOVES = "h7h6 d4d5"


def test_solver_moves_skip_the_opponent() -> None:
    moves = solver_moves(HANG_FEN, HANG_MOVES)
    assert [m.uci() for _, m in moves] == ["c1c3", "c3c7"]
    assert all(b.turn == chess.WHITE for b, _ in moves)


def test_knight_fork_fires_fork() -> None:
    first = puzzle_facts(FORK_FEN, FORK_MOVES)[0]
    assert "fork" in first
    assert "hanging" not in first


def test_capture_of_a_loose_piece_fires_hanging() -> None:
    board, move = solver_moves(HANG_FEN, HANG_MOVES)[0]
    assert "hanging" in move_facts(board, move)


def test_tags_map_themes_to_our_kinds() -> None:
    got = tags(["fork", "deflection", "mateIn2", "exposedKing", "promotion", "middlegame"])
    assert got == ["fork", "king_safety", "mate", "passed_pawn"]
    assert tags(["capturingDefender", "attraction"]) == ["overloaded"]
    assert tags(["defensiveMove", "quietMove", "zugzwang"]) == ["gap", "quiet", "threat_stopped"]


def test_agreement_counts_first_and_any_move() -> None:
    rows = [
        {"themes": ["fork"], "facts": [{"fork": ["x"]}, {}]},
        {"themes": ["fork"], "facts": [{}, {"fork": ["x"]}]},
        {"themes": ["pin"], "facts": [{"fork": ["x"]}]},
        {"themes": ["pin"], "facts": [{}]},
    ]
    fork = agreement(rows)["fork"]
    assert fork == {
        "tagged": 2,
        "tagged_first": 1,
        "tagged_any": 2,
        "untagged": 2,
        "untagged_first": 1,
        "untagged_any": 1,
    }
    assert agreement(rows)["pin"]["tagged_any"] == 0


def test_pick_reads_takes_misses_and_extras() -> None:
    rows = [{"themes": ["fork"], "facts": [{}]} for _ in range(5)]
    rows += [{"themes": ["pin"], "facts": [{"fork": ["x"]}]} for _ in range(2)]
    picked = pick_reads(rows, "fork", 3)
    sides = [side for side, _ in picked]
    assert sides.count("extra") == 2
    assert sides.count("miss") == 4


def _parquet(tmp_path: Path) -> Path:
    path = tmp_path / "p.parquet"
    con = duckdb.connect()
    con.sql(
        "create table p as select 'id' || i as PuzzleId, 'f' as FEN, 'm' as Moves, "
        "800 + (i % 4) * 400 as Rating, 100 as NbPlays, 90 as Popularity, "
        "case when i % 3 = 0 then 'fork pin' when i % 3 = 1 then 'skewer' else 'mate' end "
        "as Themes, case when i % 10 = 0 then 'test' else 'train' end as split "
        "from range(400) t(i)"
    )
    con.sql(f"copy p to '{path.as_posix()}' (format parquet)")
    return path


def test_draw_fills_strata_without_repeats(tmp_path: Path) -> None:
    path = _parquet(tmp_path)
    rows = draw(path, seed=7, per=3, rest=2, kinds={"fork": ("fork",), "pin": ("pin",)})
    ids = [r["id"] for r in rows]
    assert len(ids) == len(set(ids)) == 4 * 3 * 2 + 4 * 2
    assert all(r["split"] == "train" for r in rows)
    assert sum("fork" in r["themes"] for r in rows) >= 12
    again = draw(path, seed=7, per=3, rest=2, kinds={"fork": ("fork",), "pin": ("pin",)})
    assert [r["id"] for r in again] == ids


def test_pick_reads_can_judge_the_first_move_only() -> None:
    rows = [{"themes": ["pin"], "facts": [{}, {"fork": ["x"]}]}]
    assert pick_reads(rows, "fork", 3, first=True) == []
    assert len(pick_reads(rows, "fork", 3)) == 1


def test_checking_fork_fires_fork() -> None:
    assert "fork" in puzzle_facts(CHECK_FORK_FEN, CHECK_FORK_MOVES)[0]


def test_move_that_uses_an_old_pin_fires_pin() -> None:
    board, move = solver_moves(USED_PIN_FEN, USED_PIN_MOVES)[0]
    assert move_facts(board, move)["pin"] == ["d5 uses the pin of the knight on c6."]


def test_map_fixes_keep_the_sample_strata() -> None:
    assert "overloaded" not in KINDS
    assert KINDS["discovered"] == ("discoveredAttack", "discoveredCheck")
    assert STRATA["overloaded"] == ("deflection", "capturingDefender")
    assert STRATA["discovered"] == ("discoveredAttack",)
