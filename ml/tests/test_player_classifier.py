import json
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pytest

from premove_ml import player_classifier as pcl
from premove_ml import player_styles as ps

# Three planted styles by player number: fast, slow, and slow with long thinks. The style
# starts at game 0, or at game `start` to prove that labels come from later games.
TABLE = """
copy (
  select 'p' || p as mover_id, timestamp '2026-10-01' + interval (g * 7) hour as played_at,
    1500 + p % 7 * 50 as elo, 1500 as opp_elo, if(g % 2 = 0, 'w', 'b') as color,
    600 as base_s, 0 as inc_s, 'o' || (g % 4) as opening, (g % 3) / 2.0 as score,
    'Normal' as termination, 30 as moves, 27 as timed,
    27 * (if(g >= {start}, p % 3, 1) + 2 * random()) as log_think,
    27 * (60 + 9 * random()) as log_think_sq, (9 * random())::int as fast,
    if(g >= {start}, (p % 3 = 2)::int, 0) + random() as longest, random() as clock_low,
    (9 * random())::int as takes, (9 * random())::int as pawn_moves,
    (3 * random())::int as pawn_far, 15 as piece_moves, (5 * random())::int as piece_far,
    (4 * random())::int as queen_moves, 22 as not_endgame,
    if(random() < 0.9, 9 + (4 * random())::int, null) as castle_ply,
    random() < 0.2 as castle_long, (20 * random())::int as queens_on,
    (9 * random())::int as pieces_40, (3 * random())::int as down_but_fine,
    (3 * random())::int as uneven_level, 12 as level_moves, random() as swing,
    random() as best_w, random() as worst_w, random() as last_w, 9 as n_opening,
    12 as n_middle, 9 as n_endgame, 20 * random() as loss_opening,
    50 * random() as loss_middle, 40 * random() as loss_endgame
  from range(240) t(p), range(112) u(g)
) to '{path}' (format parquet)
"""


def _run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, start: int, *flags: str) -> Any:
    table = tmp_path / "player-games.parquet"
    with duckdb.connect() as con:  # one thread, so the seed fixes every random value
        con.execute("set threads = 1; select setseed(0.4)")
        con.execute(TABLE.format(path=table.as_posix(), start=start))
    monkeypatch.setattr(pcl, "FIRST_GAMES", (10, 50))
    monkeypatch.setattr(pcl, "BOOTSTRAPS", 50)
    args = ["--games", str(table), "--out-dir", str(tmp_path), "--types", "3", "--no-mlflow"]
    assert pcl.main([*args, *flags]) == 0
    split = "test" if "--final" in flags else "validation"
    return json.loads((tmp_path / f"placing-v1-{split}" / "manifest.json").read_text("utf-8"))


def test_planted_types_are_found_from_ten_games(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    report = _run(tmp_path, monkeypatch, 0)
    held = [ps.split_of_player(f"p{i}") for i in range(240)].count("validation")
    assert report["players"]["held"] == held
    assert 0 <= report["grid_same_code"]["10"] <= 1
    rows = report["by_games"]["10"]
    assert rows["nearest"]["accuracy"] > 0.9
    assert rows["logistic"]["accuracy"] > 0.8  # learns from 150 players only
    assert rows["most_common"]["accuracy"] < 0.6


def test_a_style_that_starts_later_cannot_be_seen_early(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    report = _run(tmp_path, monkeypatch, 50, "--final")
    assert report["held_split"] == "test"
    rows = report["by_games"]["50"]
    assert max(r["accuracy"] for r in rows.values()) < 0.6


def test_score_counts_accuracy_top_two_and_gain() -> None:
    truth = np.array([0, 1, 2, 2])
    base = np.eye(3)[[0, 0, 0, 0]]
    model = np.array([[0.6, 0.3, 0.1], [0.5, 0.4, 0.1], [0.2, 0.2, 0.6], [0.5, 0.3, 0.2]])
    got = pcl.score({"nearest": base, "logistic": model}, truth)
    assert got["nearest"]["accuracy"] == 0.25
    assert (got["logistic"]["accuracy"], got["logistic"]["gain"]) == (0.5, 0.25)
    assert got["logistic"]["top_two"] == 0.75
    assert (got["logistic"]["sure_share"], got["logistic"]["sure_accuracy"]) == (0.0, None)
    sure = pcl.score({"nearest": base, "logistic": np.eye(3)[[0, 1, 2, 0]]}, truth)["logistic"]
    assert (sure["sure_share"], sure["sure_accuracy"]) == (1.0, 0.75)
    assert "top_two" not in got["nearest"]
