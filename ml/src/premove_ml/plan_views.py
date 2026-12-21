"""c20 plan chains: engine views of what the mover wants next, on the pool half of new authors.

The laptop picks the moves (`--build`): pool-half study moves whose author names planned moves
(`steps`), and a fixed sample of pool moves with no label. Kaggle runs the engine on them. For
each move it stores the replies, the mover's own moves when the opponent passes up to three
times (`alone`), and the lines before the move. The locked half is never written out.

    uv run --package premove-ml python -m premove_ml.plan_views --build
    uv run --package premove-ml python -m premove_ml.kaggle_run data --job plans --user <name>
    uv run --package premove-ml python -m premove_ml.kaggle_run push --job plans --user <name>
"""

import argparse
import hashlib
import json
import random
import sys
import time
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import chess
import chess.engine

from premove_ml.paths import DATA_DIR, MLRUNS_DIR
from premove_ml.theme_features import _write_json

VERSION = "v1"
ROWS_FILE = "c20-pool-steps.jsonl"
SOURCE = DATA_DIR / "study-fresh" / "rows.jsonl"
INPUTS = DATA_DIR / "plan-views" / "inputs-v1"
NODES = 60_000
"""Nodes per line, as the laptop runs in `ml/data/families/plans/collect.py`."""
OTHERS = 250
SEED = 17
PASSES = 3
"""The opponent passes at most this many times in a row for `alone`."""

type View = dict[str, Any]


def in_pool(account: str) -> bool:
    """The pool half of the new authors (c21): sha256("lock:" + account) is even."""
    return int(hashlib.sha256(f"lock:{account}".encode()).hexdigest(), 16) % 2 == 0


def build_rows(rows: Iterable[Mapping[str, Any]], others: int = OTHERS) -> list[dict[str, Any]]:
    """Pool moves with `steps`, then `others` pool moves with no label, shuffled by `SEED`."""
    named, plain = [], []
    for row in rows:
        if not in_pool(row["account"]):
            continue
        pick = {k: row[k] for k in ("account", "fen", "move")}
        pick |= {"steps": row.get("steps") or [], "idea": row.get("idea") or []}
        if pick["steps"]:
            named.append(pick)
        elif not pick["idea"]:
            plain.append(pick)
    rng = random.Random(SEED)
    chosen = named + rng.sample(plain, min(others, len(plain)))
    rng.shuffle(chosen)
    return chosen


def look(engine: chess.engine.SimpleEngine, board: chess.Board, k: int, nodes: int) -> list[Any]:
    """The top `k` lines: [score for the side to move, first 12 moves], best first."""
    if board.is_game_over() or not board.is_valid():
        return []
    infos = engine.analyse(board, chess.engine.Limit(nodes=nodes * k), multipv=k, game=object())
    infos = infos if isinstance(infos, list) else [infos]
    return [
        [
            x["score"].pov(board.turn).score(mate_score=10000),
            [m.uci() for m in x.get("pv", [])[:12]],
        ]
        for x in infos
        if "score" in x
    ]


def view(engine: chess.engine.SimpleEngine, row: Mapping[str, Any], nodes: int) -> View:
    """One move's engine view, in the shape of the laptop's `views.jsonl`."""
    board = chess.Board(row["fen"])
    move = chess.Move.from_uci(row["move"])
    out: View = {k: row[k] for k in ("fen", "move", "steps", "idea", "account")}
    if move not in board.legal_moves:
        return out | {"skip": 1}
    after = board.copy(stack=False)
    after.push(move)
    out["replies"] = look(engine, after, 4, nodes)
    alone, cur = [], after.copy(stack=False)
    for i in range(PASSES):
        if cur.is_check() or cur.is_game_over():
            break
        cur.push(chess.Move.null())
        if not cur.is_valid():
            break
        lines = look(engine, cur, 3 if i == 0 else 1, nodes)
        if not lines or not lines[0][1]:
            break
        if i == 0:
            out["pass"] = lines
        step = chess.Move.from_uci(lines[0][1][0])
        alone.append(step.uci())
        cur.push(step)
    out["alone"] = alone
    out["before"] = look(engine, board, 3, nodes)
    return out


_worker: dict[str, Any] = {}


def _start(engine_path: str, nodes: int) -> None:
    engine = chess.engine.SimpleEngine.popen_uci(engine_path)
    engine.configure({"Threads": 1, "Hash": 64})
    _worker.update(engine=engine, nodes=nodes)


def _one(row: Mapping[str, Any]) -> View:
    return view(_worker["engine"], row, _worker["nodes"])


def views(
    rows: Sequence[Mapping[str, Any]],
    workers: int,
    engine_path: str,
    nodes: int,
    one: Callable[[Mapping[str, Any]], View] | None = None,
) -> Iterator[View]:
    """Views in row order. `one` replaces the engine in tests."""
    if one is not None:
        yield from map(one, rows)
        return
    with Pool(workers, initializer=_start, initargs=(engine_path, nodes)) as pool:
        yield from pool.imap(_one, rows, chunksize=4)


def summarize(out: Sequence[View], seconds: float) -> dict[str, Any]:
    """Counts for the manifest."""
    done = [v for v in out if not v.get("skip")]
    return {
        "rows": len(out),
        "skipped": len(out) - len(done),
        "named": sum(bool(v["steps"]) for v in done),
        "chains": sum(len(v["steps"]) >= 2 for v in done),
        "others": sum(not v["steps"] for v in done),
        "seconds": round(seconds),
    }


def run(
    rows: Sequence[Mapping[str, Any]],
    folder: Path,
    workers: int,
    engine_path: str,
    nodes: int,
    meta: Mapping[str, Any],
    one: Callable[[Mapping[str, Any]], View] | None = None,
) -> dict[str, Any]:
    """Write `views.jsonl` and `manifest.json`. Returns the manifest."""
    folder.mkdir(parents=True, exist_ok=True)
    start, out = time.monotonic(), []
    with (folder / "views.jsonl").open("w", newline="\n") as f:
        for i, v in enumerate(views(rows, workers, engine_path, nodes, one), 1):
            out.append(v)
            f.write(json.dumps(v) + "\n")
            if i % 20 == 0:
                print(f"{i}/{len(rows)}", flush=True)
    manifest = {"version": VERSION, "nodes": nodes, **meta} | summarize(
        out, time.monotonic() - start
    )
    _write_json(folder / "manifest.json", manifest)
    return manifest


def log_manifest(manifest: Mapping[str, Any], mlruns_dir: Path) -> None:
    """Log one MLflow run in the `plan-views` experiment from a finished manifest."""
    import mlflow

    from premove_ml.tracking import start_run

    with start_run("plan-views", mlruns_dir):
        mlflow.log_params({k: manifest[k] for k in ("version", "commit", "nodes", "engine")})
        mlflow.log_metrics({k: manifest[k] for k in ("rows", "named", "chains", "others")})


def main(argv: Sequence[str] | None = None) -> int:
    """Pick the moves on the laptop (`--build`), or run the engine (Kaggle, or `--limit`)."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--build", action="store_true", help="write the pool rows and stop")
    parser.add_argument("--rows", type=Path, default=INPUTS / ROWS_FILE)
    parser.add_argument("--out-dir", type=Path, default=DATA_DIR / "plan-views")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--limit", type=int, help="first N rows")
    parser.add_argument("--commit", help="code commit (the Kaggle kernel passes it)")
    parser.add_argument("--engine", type=Path, help="native Stockfish binary")
    parser.add_argument("--nodes", type=int, default=NODES)
    parser.add_argument("--no-mlflow", action="store_true", help="skip the MLflow run")
    args = parser.parse_args(argv)
    if args.build:
        with SOURCE.open(encoding="utf-8") as f:
            rows = build_rows(json.loads(line) for line in f)
        args.rows.parent.mkdir(parents=True, exist_ok=True)
        with args.rows.open("w", newline="\n") as f:
            f.writelines(json.dumps(r) + "\n" for r in rows)
        named = sum(bool(r["steps"]) for r in rows)
        print(f"Wrote {len(rows)} pool rows to {args.rows}: {named} with steps.")
        return 0
    if args.engine is None or not args.engine.exists():
        print(f"error: no engine at {args.engine}.", file=sys.stderr)
        return 1
    commit = args.commit
    if commit is None:
        from premove_ml.theme_features import _code_state

        commit = _code_state()[0]
    probe = chess.engine.SimpleEngine.popen_uci(str(args.engine))
    name = probe.id.get("name")
    probe.quit()
    with args.rows.open(encoding="utf-8") as f:
        rows = [json.loads(line) for line in f]
    rows = rows if args.limit is None else rows[: args.limit]
    folder = args.out_dir / (f"views-{VERSION}" + ("" if args.limit is None else "-sample"))
    meta = {"commit": commit, "engine": name, "seed": SEED}
    manifest = run(rows, folder, args.workers, str(args.engine), args.nodes, meta)
    if not args.no_mlflow:
        log_manifest(manifest, MLRUNS_DIR)
    print(json.dumps(manifest, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
