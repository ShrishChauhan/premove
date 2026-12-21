import json
from pathlib import Path

import duckdb
import numpy as np
import pytest

from premove_ml import player_types

RNG = np.random.default_rng(7)

FAKE_TABLE = """
copy (
  select 'p' || p as mover_id, timestamp '2026-10-15' + interval (g % 2 * 31) day as played_at,
    1500 + p % 300 as elo, 1500 as opp_elo, case when g % 3 = 0 then 'w' else 'b' end as color,
    600 as base_s, 0 as inc_s, 'o' || (g % 4) as opening, (g % 3) / 2.0 as score,
    'Normal' as termination, 30 as moves, 27 as timed,
    27 * (1.5 + sin(p) + random()) as log_think, 27 * 12 + 60 * random() as log_think_sq,
    (5 + 5 * cos(p) + 9 * random())::int as fast, random() as longest, random() as clock_low,
    (6 + 3 * sin(3 * p) + 4 * random())::int as takes, (9 * random())::int as pawn_moves,
    (3 * random())::int as pawn_far, 15 as piece_moves, (5 * random())::int as piece_far,
    (4 * random())::int as queen_moves, 22 as not_endgame,
    case when random() < 0.9 then 9 end as castle_ply, random() < 0.2 as castle_long,
    20 as queens_on, 9 as pieces_40, (3 * random())::int as down_but_fine, 3 as uneven_level,
    12 as level_moves, random() as swing, random() as best_w, random() as worst_w,
    random() as last_w, 9 as n_opening, 12 as n_middle, 9 as n_endgame,
    20 * random() as loss_opening, 50 * random() as loss_middle, 40 * random() as loss_endgame
  from range(400) t(p), range(60) u(g)
) to '{path}' (format parquet)
"""


def test_the_study_keeps_planted_styles_and_never_reads_test_players(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    table = tmp_path / "player-games.parquet"
    with duckdb.connect() as con:  # one thread, so the seed fixes every random value
        con.execute("set threads = 1; select setseed(0.4)")
        con.execute(FAKE_TABLE.format(path=table.as_posix()))
    monkeypatch.setattr(player_types, "GROUP_KS", [2, 3])
    monkeypatch.setattr(player_types, "TYPE_KS", [3])
    monkeypatch.setattr(player_types, "NULLS", 5)
    monkeypatch.setattr(player_types, "MIN_PLAYERS", 20)
    args = ["--games", str(table), "--out-dir", str(tmp_path), "--workers", "1", "--no-mlflow"]
    assert player_types.main(args) == 0
    out = tmp_path / "discover-v2"
    report = json.loads((out / "manifest.json").read_text("utf-8"))
    assert {"pace", "fast_moves", "takes"} <= set(report["kept"])
    assert not {"queen_moves", "saves", "swing"} & set(report["kept"])
    assert set(report["types"][0]["same_type"]) == {"20", "30"}
    assert report["groups"]["real_groups"] == []
    assert len(report["axis_repeat"]["20"]) == len(report["loadings"][0])
    means = duckdb.sql(f"select distinct split from '{(out / 'player-means.parquet').as_posix()}'")
    assert means is not None
    assert {r[0] for r in means.fetchall()} == {"build", "validation"}


def test_space_folds_related_measures_into_one_axis() -> None:
    base = RNG.normal(size=(2000, 2))
    noise = 0.3 * RNG.normal(size=(2000, 5))
    x = np.column_stack([base[:, 0]] * 3 + [base[:, 1]] * 2) + noise
    space = player_types.Space(x, np.ones(5, bool))
    z = space(x)
    assert z.shape == (2000, 2)
    np.testing.assert_allclose(np.cov(z.T), np.eye(2), atol=0.05)
    found = np.abs(np.corrcoef(z.T, base.T)[:2, 2:])
    assert sorted(found.max(axis=0) > 0.95) == [True, True]
