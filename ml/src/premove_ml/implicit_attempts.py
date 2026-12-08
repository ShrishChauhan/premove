"""Implicit tactic attempts from real games (H0): each tactic chance becomes found or missed.

A player never sees a puzzle in a game. But after the opponent's mistake there is often one
winning move. When that move is a fork, a pin or a free piece, the game holds an attempt at that
theme, and the player either found it or missed it. These attempts are learner data for H1 and
H2, taken from games instead of from training sessions.

Rules, all thresholds from `premove_chess.move_tags`:
1. Opportunity: the opponent's last move lost 10 or more win-chance points (`MISTAKE_DROP`).
2. Critical: the second-best move loses 10 or more points (`criticality` is "critical").
3. Themes: the rule tagger on the best line, kept to `THEMES`. One attempt per theme.
4. Found: the played move lost under 5 points (`INACCURACY_DROP`). Else missed.

Rules 1 and 4 use the Lichess evals in the dump. Rules 2 and 3 use the product line search,
because the dump has no second line and no best line.
"""

import argparse
import contextlib
import os
import queue
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import chess
import chess.engine
import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from premove_chess import Cp, Eval, Line, Mate
from premove_chess.move_tags import INACCURACY_DROP, MISTAKE_DROP, criticality
from premove_chess.themes import tag_line
from premove_chess.win_chance import mover_drop
from premove_ml import dump_extract
from premove_ml.paths import DATA_DIR, MLRUNS_DIR
from premove_ml.theme_features import _code_state, _read_json, _take_lock, _write_json
from premove_ml.think_lines import ENGINE_JS, MULTIPV, NODES, engine_info, open_engine

ATTEMPTS_VERSION = "v1"
"""Bump on any rule change, so attempts from different rules never mix."""
THEMES = ("fork", "pin", "hangingPiece")
"""The H0 themes. Rules v2 of the tagger tag them from one line."""
PV_PLIES = 8
"""Best-line moves passed to the tagger. Forks and pins resolve within a few moves."""
PER_BAND = 2_500
"""Players per band. Two bands give 5,000 players (H0 plan, decision 2)."""
MIN_GAMES = 10
"""Analysed games a player needs in the month to be sampled."""
BAND_ELO = 1600
"""Median rating that splits the low band (800 to 1599) from the high band."""
SHARD_ROWS = 5_000
DUCKDB_MEMORY = "512MB"
EngineFactory = Callable[[], Any]


@dataclass(frozen=True, slots=True)
class PvLine:
    """One engine line: its moves in UCI, and the eval from White's view."""

    pv: tuple[str, ...]
    eval: Eval


def search_pv(engine: Any, fen: str) -> list[PvLine]:
    """The product line search (10,000 nodes, MultiPV 2, cleared hash), with each line's moves.

    `think_lines.search` keeps only each line's first move. The tagger needs the whole line.
    """
    infos = engine.analyse(
        chess.Board(fen), chess.engine.Limit(nodes=NODES), multipv=MULTIPV, game=object()
    )
    out = []
    for item in sorted(infos, key=lambda i: int(i.get("multipv", 1))):
        pv, score = item.get("pv"), item.get("score")
        if not pv or score is None or int(item.get("multipv", 1)) > MULTIPV:
            continue
        white = score.white()
        mate = white.mate()
        value: Eval = Mate(mate) if mate is not None else Cp(int(white.score()))
        out.append(PvLine(tuple(m.uci() for m in pv[:PV_PLIES]), value))
    return out


def _eval(row: Mapping[str, Any], when: str) -> Eval | None:
    cp, mate = row.get(f"eval_{when}_cp"), row.get(f"eval_{when}_mate")
    if mate is not None:
        return Mate(int(mate))
    return None if cp is None else Cp(int(cp))


def _drop(row: Mapping[str, Any]) -> float | None:
    """The mover's win-chance loss from the dump's Lichess evals, or None without both evals."""
    before, after = _eval(row, "before"), _eval(row, "after")
    if before is None or after is None:
        return None
    return mover_drop(row["fen_before"], before, after)


def is_opportunity(prev: Mapping[str, Any]) -> bool:
    """True when the opponent's move (a dump row) lost `MISTAKE_DROP` points or more."""
    drop = _drop(prev)
    return drop is not None and drop >= MISTAKE_DROP


def attempts(
    row: Mapping[str, Any], prev: Mapping[str, Any], lines: Sequence[PvLine]
) -> list[dict[str, Any]]:
    """The attempts in one dump position, one per theme. Empty when the rules do not apply.

    Args:
        row: The dump row of the mover's move: `fen_before`, `uci` and the Lichess evals.
        prev: The dump row of the opponent's move just before it.
        lines: `search_pv` on `row["fen_before"]`, best first.

    Returns:
        Dicts with `theme`, `found` and `gap` (win-chance points between the two lines).
    """
    drop = _drop(row)
    if drop is None or not is_opportunity(prev) or not lines:
        return []
    fen = row["fen_before"]
    plain = [Line(line.pv[0], line.eval) for line in lines]
    if criticality(fen, plain) != "critical":
        return []
    gap = mover_drop(fen, lines[0].eval, lines[1].eval)
    tags = tag_line(chess.Board(fen), lines[0].pv)
    found = drop < INACCURACY_DROP
    return [{"theme": t, "found": found, "gap": gap} for t in THEMES if t in tags]


# Run over a dump month (H0b2).

OUT_SCHEMA = pa.schema(
    [
        ("game_id", pa.string()),
        ("ply", pa.int32()),
        ("split", pa.string()),
        ("player_id", pa.string()),
        ("band", pa.string()),
        ("mover_elo", pa.int32()),
        ("opp_elo", pa.int32()),
        ("played_at", pa.timestamp("s", tz="UTC")),
        ("speed", pa.string()),
        ("phase", pa.string()),
        ("think_s", pa.float32()),
        ("theme", pa.string()),
        ("found", pa.bool_()),
        ("gap", pa.float32()),
    ]
)
"""One row per attempt and theme. Holds keys and counts, never a name or a position."""

_ROW = ["fen_before", "uci", "eval_before_cp", "eval_before_mate", "eval_after_cp"]
_ROW += ["eval_after_mate"]
_KEEP = ["game_id", "ply", "split", "mover_elo", "opp_elo", "played_at", "speed", "phase"]
_KEEP += ["think_s"]


def _connect(spill: str) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    for setting in (
        "SET enable_progress_bar = false",
        f"SET memory_limit = '{DUCKDB_MEMORY}'",
        "SET threads = 2",
        f"SET temp_directory = '{Path(spill).as_posix()}'",
    ):
        con.execute(setting)
    return con


def _source(dump_dir: Path) -> str:
    return "'" + (dump_dir / "shard-*.parquet").as_posix().replace("'", "''") + "'"


def sample_players(
    dump_dir: Path, per_band: int = PER_BAND, min_games: int = MIN_GAMES
) -> pa.Table:
    """Pick up to `per_band` players per band, each with `min_games` games or more.

    Plies 1 and 2 hold each game's White and Black once, so they count games without a scan of
    every ply. The band comes from the player's median rating in the month. Players are taken in
    md5 order of the key, so the same dump always gives the same sample.

    Returns:
        `player_id`, `band`, `games` and `elo`, in band then md5 order.
    """
    query = f"""
        WITH p AS (
            SELECT mover_id AS player_id, count(*) AS games, median(mover_elo) AS elo
            FROM read_parquet({_source(dump_dir)}) WHERE ply <= 2
            GROUP BY mover_id HAVING count(*) >= {int(min_games)}
        ), b AS (
            SELECT *, CASE WHEN elo < {BAND_ELO} THEN 'low' ELSE 'high' END AS band FROM p
        ), r AS (
            SELECT *, row_number() OVER (PARTITION BY band ORDER BY md5(player_id)) AS k FROM b
        )
        SELECT player_id, band, games, elo FROM r WHERE k <= {int(per_band)} ORDER BY band, k
    """
    with tempfile.TemporaryDirectory() as spill:
        con = _connect(spill)
        try:
            return con.sql(query).to_arrow_table()
        finally:
            con.close()


def _candidate_batches(dump_dir: Path, players: pa.Table) -> Iterator[list[dict[str, Any]]]:
    """Every move of a sampled player from ply 2 on, with the opponent's move before it.

    One dump shard at a time. A shard holds whole games, so `lag()` over a game never needs
    another shard. A join over the whole month ran out of the 512 MB DuckDB limit.
    """
    cols = ", ".join(_ROW + _KEEP)
    prev = ", ".join(f"lag({c}) OVER (PARTITION BY game_id ORDER BY ply) AS prev_{c}" for c in _ROW)
    with tempfile.TemporaryDirectory() as spill:
        con = _connect(spill)
        try:
            con.execute("SET preserve_insertion_order = false")
            con.register("players", players)
            for shard in sorted(dump_dir.glob("shard-*.parquet")):
                source = "'" + shard.as_posix().replace("'", "''") + "'"
                query = f"""
                    WITH g AS (
                        SELECT {cols}, mover_id, {prev}
                        FROM read_parquet({source})
                        WHERE game_id IN (
                            SELECT game_id FROM read_parquet({source}) d
                            JOIN players x ON x.player_id = d.mover_id WHERE d.ply <= 2
                        )
                    )
                    SELECT g.* EXCLUDE (mover_id), g.mover_id AS player_id, x.band
                    FROM g JOIN players x ON x.player_id = g.mover_id
                    WHERE g.prev_fen_before IS NOT NULL
                """
                for batch in con.sql(query).to_arrow_reader(50_000):
                    yield batch.to_pylist()
        finally:
            con.close()


def _unprefix(row: Mapping[str, Any]) -> dict[str, Any]:
    return {c: row[f"prev_{c}"] for c in _ROW}


def opportunities(dump_dir: Path, players: pa.Table) -> pa.Table:
    """The sampled players' moves right after an opponent's mistake (rule 1). No search yet."""
    keep: list[dict[str, Any]] = []
    for batch in _candidate_batches(dump_dir, players):
        keep += [r for r in batch if is_opportunity(_unprefix(r))]
    return pa.Table.from_pylist(keep)


def _shard(engines: "queue.Queue[Any]", table: pa.Table, path: Path) -> dict[str, Any]:
    engine = engines.get()
    try:
        return _search_shard(engine, table, path)
    finally:
        engines.put(engine)


def _search_shard(engine: Any, table: pa.Table, path: Path) -> dict[str, Any]:
    rows, search_s = [], 0.0
    for r in table.to_pylist():
        start = time.perf_counter()
        lines = search_pv(engine, r["fen_before"])
        search_s += time.perf_counter() - start
        for a in attempts(r, _unprefix(r), lines):
            rows.append(
                {c: r[c] for c in _KEEP} | {"player_id": r["player_id"], "band": r["band"]} | a
            )
    part = path.with_suffix(".part")
    pq.write_table(pa.Table.from_pylist(rows, schema=OUT_SCHEMA), part)
    os.replace(part, path)
    return {"searches": table.num_rows, "attempts": len(rows), "search_s": round(search_s, 3)}


class AttemptsError(Exception):
    """A check failed. The message says what to do."""


def run(
    dump_dir: Path,
    out_dir: Path,
    *,
    per_band: int = PER_BAND,
    min_games: int = MIN_GAMES,
    limit: int | None = None,
    shard_rows: int = SHARD_ROWS,
    workers: int = 2,
    engine_factory: EngineFactory = open_engine,
    mlruns_dir: Path | None = MLRUNS_DIR,
    commit: str | None = None,
    engine_info: Mapping[str, Any] | None = None,
) -> int:
    """Sample players, find their opportunities, then search every shard not written yet.

    Args:
        dump_dir: A dump v2 month folder, for example `dumps/positions-v2/2026-10`.
        out_dir: Output folder: `players.parquet`, `opportunities.parquet`, `shard-NNNN.parquet`.
        per_band: Players per band. Fixed for the life of a folder.
        min_games: Games a sampled player needs. Fixed for the life of a folder.
        limit: Search only the first N opportunities, for a sample run.
        shard_rows: Opportunities per shard. Fixed for the life of a folder.
        workers: Engines searching in parallel, one thread each.
        engine_factory: Opens one engine. Tests pass a fake.
        mlruns_dir: MLflow store for the final run. None skips MLflow.
        commit: The code commit. None reads git.
        engine_info: Engine identity for the manifest (`think_lines.engine_info()`).

    Returns:
        0 on success. 1 when a check fails. The message goes to stderr.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    lock = out_dir / "job.lock"
    if not _take_lock(lock):
        return 1
    dirty = False
    if commit is None:
        commit, dirty = _code_state()
    same = {
        "attempts_version": ATTEMPTS_VERSION,
        "nodes": NODES,
        "multipv": MULTIPV,
        "per_band": per_band,
        "min_games": min_games,
        "limit": limit,
        "shard_rows": shard_rows,
    }
    try:
        _run_locked(dump_dir, out_dir, same, workers, engine_factory)
        _write_manifest(dump_dir, out_dir, same, commit, dirty, dict(engine_info or {}), mlruns_dir)
    except AttemptsError as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
    finally:
        lock.unlink(missing_ok=True)
    return 0


def _once(path: Path, make: Callable[[], pa.Table]) -> pa.Table:
    """Read `path`, or build and write it first. Inputs are fixed for the life of a folder."""
    if not path.exists():
        part = path.with_suffix(".part")
        pq.write_table(make(), part)
        os.replace(part, path)
    return pq.read_table(path)


def _run_locked(
    dump_dir: Path,
    out_dir: Path,
    same: dict[str, Any],
    workers: int,
    engine_factory: EngineFactory,
) -> None:
    progress_path = out_dir / "progress.json"
    old = _read_json(progress_path)
    changed = [k for k, v in same.items() if old and old.get(k) != v]
    if changed:
        raise AttemptsError(
            f"{out_dir} was made with other {', '.join(changed)}. Use a new folder."
        )
    for part in out_dir.glob("*.part"):
        part.unlink()
    players = _once(
        out_dir / "players.parquet",
        lambda: sample_players(dump_dir, same["per_band"], same["min_games"]),
    )
    found = _once(out_dir / "opportunities.parquet", lambda: opportunities(dump_dir, players))
    if same["limit"] is not None:
        found = found.slice(0, same["limit"])
    rows = same["shard_rows"]
    tasks = [
        (found.slice(k * rows, rows), out_dir / f"shard-{k:04d}.parquet")
        for k in range(-(-found.num_rows // rows))
    ]
    tasks = [(t, p) for t, p in tasks if not p.exists()]
    done: dict[str, Any] = dict(old.get("done", {}))
    start = time.monotonic()

    def write_progress() -> None:
        _write_json(
            progress_path,
            same | {
                "opportunities": found.num_rows,
                "shards_left": sum(not p.exists() for _, p in tasks),
                "elapsed_s": round(float(old.get("elapsed_s", 0.0)) + time.monotonic() - start, 1),
                "updated": datetime.now(UTC).isoformat(timespec="seconds"),
                "done": done,
            },
        )  # fmt: skip

    write_progress()
    if not tasks:
        return
    engines: queue.Queue[Any] = queue.Queue()
    opened = []
    pool = ThreadPoolExecutor(min(workers, len(tasks)))
    try:
        for _ in range(min(workers, len(tasks))):
            opened.append(engine_factory())
            engines.put(opened[-1])
        futures = {pool.submit(_shard, engines, t, p): p.stem for t, p in tasks}
        for future in as_completed(futures):
            done[futures[future]] = future.result()
            write_progress()
    except BaseException:
        pool.shutdown(wait=False, cancel_futures=True)
        raise
    finally:
        for item in opened:
            with contextlib.suppress(Exception):  # The engine may be gone after a crash.
                item.quit()
        pool.shutdown(wait=True)


def _nested(counter: Counter[tuple[str, str]]) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for (band, theme), n in sorted(counter.items()):
        out.setdefault(band, {})[theme] = n
    return out


def _write_manifest(
    dump_dir: Path,
    out_dir: Path,
    same: Mapping[str, Any],
    commit: str,
    dirty: bool,
    engine: Mapping[str, Any],
    mlruns_dir: Path | None,
) -> None:
    tried: Counter[tuple[str, str]] = Counter()
    found: Counter[tuple[str, str]] = Counter()
    for f in sorted(out_dir.glob("shard-*.parquet")):
        for r in pq.read_table(f, columns=["band", "theme", "found"]).to_pylist():
            tried[(r["band"], r["theme"])] += 1
            found[(r["band"], r["theme"])] += int(r["found"])
    players = pq.read_table(out_dir / "players.parquet", columns=["band"])[0].to_pylist()
    progress = _read_json(out_dir / "progress.json")
    done = progress.get("done", {}).values()
    searches = sum(d["searches"] for d in done)
    manifest = dict(same) | dict(engine) | {
        "dump_dir": dump_dir.as_posix().rsplit("/", 2)[-2:],
        "dump_input_sha256": _read_json(dump_dir / "manifest.json").get("input", {}).get("sha256"),
        "commit": commit,
        "dirty": dirty,
        "players": dict(sorted(Counter(players).items())),
        "opportunities": progress.get("opportunities"),
        "searches": searches,
        "attempts": _nested(tried),
        "found": _nested(found),
        "ms_per_search": round(1000 * sum(d["search_s"] for d in done) / searches, 2)
        if searches
        else None,
        "elapsed_s": progress.get("elapsed_s"),
        "finished": datetime.now(UTC).isoformat(timespec="seconds"),
    }  # fmt: skip
    _write_json(out_dir / "manifest.json", manifest)
    if mlruns_dir is not None:
        _log_mlflow(manifest, mlruns_dir)


def _log_mlflow(manifest: Mapping[str, Any], mlruns_dir: Path) -> None:
    import mlflow

    from premove_ml.tracking import start_run

    with start_run("implicit-attempts", mlruns_dir):
        keys = ("attempts_version", "nodes", "per_band", "min_games", "limit", "engine_sha256")
        mlflow.log_params({k: manifest.get(k) for k in keys} | {"commit": manifest["commit"]})
        metrics = {"searches": manifest["searches"]}
        for band, themes in manifest["attempts"].items():
            for theme, n in themes.items():
                metrics[f"attempts_{band}_{theme}"] = n
                metrics[f"found_{band}_{theme}"] = manifest["found"].get(band, {}).get(theme, 0)
        mlflow.log_metrics(metrics)


def main(argv: Sequence[str] | None = None) -> int:
    """Command line entry. Try a sample first: `--limit 2000`."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--month", default="2026-10")
    parser.add_argument("--dump-dir", type=Path, help="default: dumps/positions-v2/<month>")
    parser.add_argument("--out-dir", type=Path, default=DATA_DIR / "attempts")
    parser.add_argument("--limit", type=int, help="search only the first N opportunities")
    parser.add_argument("--per-band", type=int, default=PER_BAND)
    parser.add_argument("--min-games", type=int, default=MIN_GAMES)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--node", default="node")
    parser.add_argument("--engine", type=Path, default=ENGINE_JS)
    parser.add_argument("--no-mlflow", action="store_true", help="skip the MLflow run")
    args = parser.parse_args(argv)
    version = f"positions-{dump_extract.POSITIONS_VERSION}"
    dump_dir = args.dump_dir or DATA_DIR / "dumps" / version / args.month
    if not (dump_dir / "manifest.json").exists():
        print(f"error: no finished dump in {dump_dir}. Fetch the H0a dump first.", file=sys.stderr)
        return 1
    if not args.engine.exists():
        print(f"error: no engine at {args.engine}. Run npm ci at the repo root.", file=sys.stderr)
        return 1
    name = args.month + ("-sample" if args.limit is not None else "")
    return run(
        dump_dir, args.out_dir / f"attempts-{ATTEMPTS_VERSION}" / name,
        per_band=args.per_band, min_games=args.min_games, limit=args.limit, workers=args.workers,
        engine_factory=lambda: open_engine(args.node, args.engine),
        mlruns_dir=None if args.no_mlflow else MLRUNS_DIR,
        engine_info=engine_info(args.node, args.engine),
    )  # fmt: skip


if __name__ == "__main__":
    sys.exit(main())
