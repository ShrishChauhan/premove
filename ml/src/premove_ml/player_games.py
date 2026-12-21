"""Build one row of style measures per player per game from dump positions v2.

The player types study reads this table. Every measure comes from the moves, clocks and evals
already in the dump, so no engine runs. Only players with `--min-games` games or more over all
months stay. Counts and sums are stored, not rates, so later code can pool games.

The two months take 400 million rows. Run it on Kaggle, where the dump kernels are attached:

    uv run --package premove-ml python -m premove_ml.kaggle_run push --job players --user <name>

A sample of two shards per month runs on the laptop:

    uv run --package premove-ml python -m premove_ml.player_games --limit 2 --min-games 5
"""

import argparse
import json
import multiprocessing
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import duckdb

from premove_ml.paths import DATA_DIR, MLRUNS_DIR

VERSION = "v1"
MIN_GAMES = 40
OUT_DIR = DATA_DIR / "players"
FIRST_THINK_PLY = 7
"""Each side's first three moves are left out of the clock measures."""

# The 64 squares as text, a8 first, with a dot for an empty square.
_BOARD = "replace(split_part(fen_before, ' ', 1), '/', '')"
for _n in range(1, 9):
    _BOARD = f"replace({_BOARD}, '{_n}', '{'.' * _n}')"


def _square(start: int) -> str:
    """SQL for the 1-based index in the board text of the square at `start` in the UCI move."""
    file = f"(ascii(substr(uci, {start}, 1)) - 97)"
    return f"((8 - substr(uci, {start + 1}, 1)::int) * 8 + {file} + 1)"


def _count(piece: str) -> str:
    return f"(length(board) - length(replace(board, '{piece}', '')))"


def _material(pieces: str) -> str:
    values = zip(pieces, (1, 3, 3, 5, 9), strict=True)
    return "(" + " + ".join(f"{v} * {_count(p)}" for p, v in values) + ")"


def _win(when: str) -> str:
    """SQL for the mover's win chance, 0 to 1, from the eval `before` or `after` the move.

    The logistic constant is the one Lichess uses. A mate counts as 1,000 centipawns.
    """
    cp = f"coalesce(eval_{when}_cp, 1000 * sign(eval_{when}_mate))"
    side = "case when mover = 'w' then 1 else -1 end"
    # least and greatest skip nulls, so a missing eval must leave before them.
    clipped = f"case when {cp} is not null then greatest(-1000, least(1000, {cp})) end"
    return f"(1 / (1 + exp(-0.00368208 * {side} * {clipped})))"


ROWS_SQL = f"""
with raw as (
  select *, {_BOARD} as board, {_win("before")} as w0, {_win("after")} as w1
  from read_parquet($shard)
), moves as (
  select r.*,
    lower(substr(board, {_square(1)}, 1)) as man,
    substr(board, {_square(3)}, 1) <> '.' as takes,
    case when mover = 'w' then substr(uci, 4, 1)::int else 9 - substr(uci, 4, 1)::int end as rank_to,
    case when mover = 'w' then 1 else -1 end
      * ({_material("PNBRQ")} - {_material("pnbrq")}) as material,
    board like '%Q%' and board like '%q%' as queens,
    100 * coalesce(greatest(0, w0 - w1), 0) as loss
  from raw r semi join keep using (mover_id)
), openings as (
  select game_id, string_agg(uci, ' ' order by ply) as opening
  from raw where ply <= 4 group by game_id
)
select game_id, mover_id, any_value(mover) as color, any_value(speed) as speed,
  any_value(base_s) as base_s, any_value(inc_s) as inc_s, any_value(mover_elo) as elo,
  any_value(opp_elo) as opp_elo, any_value(played_at) as played_at,
  any_value(opening) as opening,
  any_value(case when result = '1/2-1/2' then 0.5
    when (result = '1-0') = (mover = 'w') then 1 else 0 end)::float as score,
  any_value(termination) as termination,
  count(*)::int as moves,
  count(*) filter (ply >= {FIRST_THINK_PLY})::int as timed,
  sum(ln(1 + think_s)) filter (ply >= {FIRST_THINK_PLY})::float as log_think,
  sum(ln(1 + think_s) ** 2) filter (ply >= {FIRST_THINK_PLY})::float as log_think_sq,
  count(*) filter (ply >= {FIRST_THINK_PLY} and think_s <= 2)::int as fast,
  max(think_s / (base_s + 40 * inc_s)) filter (ply >= {FIRST_THINK_PLY})::float as longest,
  min(clock_after_s / (base_s + 40 * inc_s))::float as clock_low,
  count(*) filter (takes)::int as takes,
  count(*) filter (man = 'p')::int as pawn_moves,
  count(*) filter (man = 'p' and rank_to >= 5 and phase <> 'endgame')::int as pawn_far,
  count(*) filter (man in ('n', 'b', 'r', 'q') and phase <> 'endgame')::int as piece_moves,
  count(*) filter (man in ('n', 'b', 'r', 'q') and rank_to >= 5 and phase <> 'endgame')::int
    as piece_far,
  count(*) filter (man = 'q' and phase <> 'endgame')::int as queen_moves,
  count(*) filter (phase <> 'endgame')::int as not_endgame,
  min(ply) filter (man = 'k' and uci in ('e1g1', 'e1c1', 'e8g8', 'e8c8'))::int as castle_ply,
  coalesce(bool_or(man = 'k' and uci in ('e1c1', 'e8c8')), false) as castle_long,
  count(*) filter (queens)::int as queens_on,
  max(pieces) filter (ply in (39, 40))::int as pieces_40,
  count(*) filter (material <= -2 and w0 >= 0.45)::int as down_but_fine,
  count(*) filter (material <> 0 and w0 between 0.4 and 0.6)::int as uneven_level,
  count(*) filter (w0 between 0.4 and 0.6)::int as level_moves,
  stddev_pop(w0)::float as swing,
  max(w0)::float as best_w, min(w0)::float as worst_w, arg_max(w0, ply)::float as last_w,
  count(*) filter (phase = 'opening')::int as n_opening,
  count(*) filter (phase = 'middlegame')::int as n_middle,
  count(*) filter (phase = 'endgame')::int as n_endgame,
  sum(loss) filter (phase = 'opening')::float as loss_opening,
  sum(loss) filter (phase = 'middlegame')::float as loss_middle,
  sum(loss) filter (phase = 'endgame')::float as loss_endgame
from moves join openings using (game_id)
group by game_id, mover_id
order by mover_id, game_id
"""
"""All rows of a game sit in one shard, so a shard needs no other shard."""


def _connect(threads: int, memory: str) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute(f"set threads = {threads}; set memory_limit = '{memory}'")
    return con


def find_shards(dumps: Path, limit: int | None = None) -> list[Path]:
    """The v2 shards below `dumps`, at most `limit` per month."""
    months: dict[Path, list[Path]] = {}
    for path in sorted(dumps.rglob("positions-v2/*/shard-*.parquet")):
        months.setdefault(path.parent, []).append(path)
    return [p for paths in months.values() for p in paths[:limit]]


def _count_shard(task: tuple[str, str, str]) -> None:
    """Games per player in one shard. Plies 3 and 4 give each player one row per game."""
    shard, out, memory = task
    with _connect(1, memory) as con:
        con.execute(
            "copy (select mover_id, count(*)::int as games from read_parquet($shard)"
            f" where ply in (3, 4) group by mover_id) to '{out}' (format parquet)",
            {"shard": shard},
        )


def _measure_shard(task: tuple[str, str, str, str]) -> None:
    shard, keep, out, memory = task
    with _connect(1, memory) as con:
        con.execute(f"create temp table keep as select mover_id from read_parquet('{keep}')")
        con.execute(f"copy ({ROWS_SQL}) to '{out}' (format parquet)", {"shard": shard})


def build(
    shards: list[Path], out: Path, min_games: int = MIN_GAMES, workers: int = 1, memory: str = "4GB"
) -> dict[str, Any]:
    """Write `player-games.parquet` and return its counts.

    Args:
        shards: Position shards of all months.
        out: Output folder.
        min_games: Games a player needs over all shards.
        workers: Processes. Each reads one shard with one thread.
        memory: DuckDB memory limit of each process.
    """
    parts = out / "parts"
    parts.mkdir(parents=True, exist_ok=True)
    counts = [
        (s.as_posix(), (parts / f"n-{i}.part").as_posix(), memory) for i, s in enumerate(shards)
    ]
    keep = (parts / "keep.part").as_posix()
    rows = [(c[0], keep, (parts / f"g-{i}.part").as_posix(), memory) for i, c in enumerate(counts)]
    # spawn: DuckDB must not cross a fork.
    with multiprocessing.get_context("spawn").Pool(workers) as pool:
        pool.map(_count_shard, counts, chunksize=1)
        with _connect(workers, memory) as con:
            con.execute(
                "copy (select mover_id, sum(games)::int as games from read_parquet($parts)"
                f" group by mover_id having sum(games) >= {int(min_games)})"
                f" to '{keep}' (format parquet)",
                {"parts": [c[1] for c in counts]},
            )
        pool.map(_measure_shard, rows, chunksize=1)
    table = (out / "player-games.parquet").as_posix()
    with _connect(workers, memory) as con:
        con.execute(
            "copy (select * from read_parquet($parts) order by mover_id, played_at, game_id)"
            f" to '{table}' (format parquet, compression zstd)",
            {"parts": [r[2] for r in rows]},
        )
        found = con.execute(
            "select count(*), count(distinct mover_id) from read_parquet($t)", {"t": table}
        ).fetchone()
        bands = con.execute(
            "with p as (select count(*) n, avg(elo) elo from read_parquet($t) group by mover_id)"
            " select (floor(elo / 200) * 200)::int, count(*), count(*) filter (n >= 60),"
            " count(*) filter (n >= 100), count(*) filter (n >= 200) from p group by 1 order by 1",
            {"t": table},
        ).fetchall()
        players = con.execute(
            "select count(distinct mover_id) from read_parquet($parts)",
            {"parts": [c[1] for c in counts]},
        ).fetchone()
    for part in parts.glob("*.part"):
        part.unlink()
    parts.rmdir()
    assert found and players
    return {
        "shards": len(shards),
        "players_seen": players[0],
        "players_kept": found[1],
        "rows": found[0],
        "bands": {
            str(b[0]): dict(zip(("40", "60", "100", "200"), b[1:], strict=True)) for b in bands
        },
    }


def log_manifest(manifest: Mapping[str, Any], mlruns_dir: Path) -> None:
    """Log one MLflow run in the `player-games` experiment from a finished manifest."""
    import mlflow

    from premove_ml.tracking import start_run

    with start_run("player-games", mlruns_dir):
        mlflow.log_params({k: manifest[k] for k in ("version", "commit", "min_games")})
        mlflow.log_metrics({k: manifest[k] for k in ("rows", "players_kept", "seconds")})


def main(argv: list[str] | None = None) -> int:
    """Build the table and its manifest.

    Returns:
        0 on success, 1 when no shard is found.
    """
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--dumps", type=Path, default=DATA_DIR / "dumps", help="shard root")
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    parser.add_argument("--min-games", type=int, default=MIN_GAMES)
    parser.add_argument("--limit", type=int, help="shards per month")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--memory", default="700MB", help="DuckDB limit per process")
    parser.add_argument("--commit", default="unknown")
    parser.add_argument("--no-mlflow", action="store_true")
    parser.add_argument("--mlruns-dir", type=Path, default=MLRUNS_DIR)
    args = parser.parse_args(argv)
    shards = find_shards(args.dumps, args.limit)
    if not shards:
        print(f"error: no positions-v2 shards under {args.dumps}.", file=sys.stderr)
        return 1
    suffix = "" if args.limit is None else "-sample"
    out = args.out_dir / f"player-games-{VERSION}{suffix}"
    out.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    result = build(shards, out, args.min_games, args.workers, args.memory)
    manifest = {
        "version": VERSION,
        "commit": args.commit,
        "months": sorted({s.parent.name for s in shards}),
        "min_games": args.min_games,
        **result,
        "seconds": round(time.perf_counter() - started, 1),
    }
    text = json.dumps(manifest, indent=2) + "\n"
    (out / "manifest.json").write_text(text, "utf-8", newline="\n")
    print(text)
    if not args.no_mlflow:
        log_manifest(manifest, args.mlruns_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
