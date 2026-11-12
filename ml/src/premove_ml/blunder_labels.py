r"""Blunder labels (E6) for the line search sample, from the Lichess evals in the dump.

Run from the repo root, after `premove_ml.think_lines`:

    uv run --package premove-ml python -m premove_ml.blunder_labels --month 2026-10

A move is a blunder when the mover loses `BLUNDER_DROP` win-chance points or more. That is the
product rule in `premove_chess.move_tags.error_class`. The sample keeps no evals, so one DuckDB
query joins each sample row to its dump row on (game_id, ply). The output keeps the order of the
line search shards: `<split>.parquet` with `game_id`, `ply`, `drop` and `blunder`, plus a
`manifest.json` with counts only, never a position.
"""

import argparse
import hashlib
import json
import shutil
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import chess
import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from premove_chess import BLUNDER_DROP, Cp, Eval, Mate
from premove_chess.win_chance import mover_drop
from premove_ml.paths import DATA_DIR

LABELS_VERSION = "v1"
SPLITS = ("train", "validation", "test")
DUCKDB_MEMORY = "512MB"


class LabelsError(Exception):
    """A check failed. The message says what to do."""


def _eval(cp: int | None, mate: int | None) -> Eval | None:
    if mate is not None:
        return Mate(mate)
    return None if cp is None else Cp(cp)


def move_drop(
    fen_before: str,
    uci: str,
    before_cp: int | None,
    before_mate: int | None,
    after_cp: int | None,
    after_mate: int | None,
) -> float:
    """The mover's win-chance drop for one dump move. Evals are from White's view.

    The final move of a mate or stalemate has no eval after. The move is played: checkmate
    scores as mate 0 with the opponent to move, stalemate as 0 cp.

    Raises:
        LabelsError: No eval before, or no eval after on a move that does not end the game.
    """
    before = _eval(before_cp, before_mate)
    if before is None:
        raise LabelsError("A sample row has no eval before the move. The sample starts at ply 3.")
    after = _eval(after_cp, after_mate)
    if after is None:
        board = chess.Board(fen_before)
        board.push_uci(uci)
        if board.is_checkmate():
            after = Mate(0)
        elif board.is_stalemate():
            after = Cp(0)
        else:
            raise LabelsError("A move without an eval after does not end the game.")
    return mover_drop(fen_before, before, after)


def is_blunder(drop: float) -> bool:
    """True when the drop reaches `BLUNDER_DROP` points, as `error_class` decides."""
    return drop >= BLUNDER_DROP


def connect(spill: Path, data_dir: Path = DATA_DIR) -> duckdb.DuckDBPyConnection:
    """A DuckDB connection under 512 MB that spills only inside `data_dir` (Cowork change 4).

    The system drive is faulty, so the spill folder must sit on the data drive.
    """
    if not spill.resolve().is_relative_to(data_dir.resolve()):
        raise LabelsError(f"The spill folder {spill} is outside {data_dir}.")
    spill.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    for setting in (
        "SET enable_progress_bar = false",
        f"SET memory_limit = '{DUCKDB_MEMORY}'",
        "SET threads = 2",
        f"SET temp_directory = '{spill.as_posix()}'",
    ):
        con.execute(setting)
    return con


def _glob(path: Path) -> str:
    return "'" + path.as_posix().replace("'", "''") + "'"


def _join(con: duckdb.DuckDBPyConnection, dump_dir: Path, lines_dir: Path) -> pa.Table:
    """All sample rows of all splits with their dump move and evals, in shard order.

    One scan of the dump shards. Lines rows keep their file and row order.
    """
    keys = " UNION ALL ".join(
        f"""SELECT '{s}' AS split, game_id, ply, fen_before, filename, file_row_number
            FROM read_parquet({_glob(lines_dir / s / "*.parquet")},
                              filename = true, file_row_number = true)"""
        for s in SPLITS
    )
    query = f"""
        WITH k AS ({keys})
        SELECT k.split, k.game_id, k.ply, k.fen_before, d.uci,
               d.eval_before_cp, d.eval_before_mate, d.eval_after_cp, d.eval_after_mate,
               d.game_id IS NULL AS missing
        FROM k LEFT JOIN (
            SELECT game_id, ply, uci, eval_before_cp, eval_before_mate,
                   eval_after_cp, eval_after_mate
            FROM read_parquet({_glob(dump_dir / "shard-*.parquet")})
        ) d ON d.game_id = k.game_id AND d.ply = k.ply
        ORDER BY k.split, k.filename, k.file_row_number
    """
    return con.sql(query).to_arrow_table()


def _sha256(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def label(
    dump_dir: Path, lines_dir: Path, out_dir: Path, spill_root: Path = DATA_DIR
) -> dict[str, Any]:
    """Label every line search sample row. Write one Parquet file per split and the manifest.

    Raises:
        LabelsError: A sample row has no dump row, or a row lacks the evals it needs.
    """
    from premove_ml.tracking import git_commit

    start = time.monotonic()
    spill = spill_root / "blunder" / "tmp-spill"
    con = connect(spill, data_dir=spill_root)
    try:
        joined = _join(con, dump_dir, lines_dir)
    finally:
        con.close()
        shutil.rmtree(spill, ignore_errors=True)
    rows = joined.to_pylist()
    missing = sum(1 for r in rows if r["missing"])
    if missing:
        raise LabelsError(f"{missing} sample rows have no dump row. Check --month.")
    out_dir.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    positives: dict[str, int] = {}
    for split in SPLITS:
        part = [r for r in rows if r["split"] == split]
        drops = [
            move_drop(
                r["fen_before"],
                r["uci"],
                r["eval_before_cp"],
                r["eval_before_mate"],
                r["eval_after_cp"],
                r["eval_after_mate"],
            )
            for r in part
        ]
        table = pa.table(
            {
                "game_id": pa.array([r["game_id"] for r in part], pa.string()),
                "ply": pa.array([r["ply"] for r in part], pa.int32()),
                "drop": pa.array(drops, pa.float32()),
                "blunder": pa.array([is_blunder(d) for d in drops], pa.bool_()),
            }
        )
        pq.write_table(table, out_dir / f"{split}.parquet")
        counts[split] = len(part)
        positives[split] = sum(is_blunder(d) for d in drops)
    manifest = {
        "labels_version": LABELS_VERSION,
        "blunder_drop": BLUNDER_DROP,
        "rows": counts,
        "positives": positives,
        "missing_joins": missing,
        "commit": git_commit(),
        "dump_manifest_sha256": _sha256(dump_dir / "manifest.json"),
        "lines_manifest_sha256": _sha256(lines_dir / "manifest.json"),
        "seconds": round(time.monotonic() - start, 1),
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", "utf-8")
    return manifest


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--month", default="2026-10")
    parser.add_argument("--dump-dir", type=Path, help="default: dumps/positions-v1/<month>")
    parser.add_argument("--lines-dir", type=Path, help="default: think/lines-v1/<month>")
    parser.add_argument("--out-dir", type=Path, help="default: blunder/labels-v1/<month>")
    parser.add_argument("--spill-root", type=Path, default=DATA_DIR)
    return parser.parse_args(argv)


def _rates(manifest: Mapping[str, Any]) -> str:
    return ", ".join(
        f"{s} {manifest['positives'][s]:,} of {n:,} ({manifest['positives'][s] / max(n, 1):.2%})"
        for s, n in manifest["rows"].items()
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Run the label job. Returns 0 on success, 1 when an input folder is missing."""
    args = _parse_args(argv)
    dump = args.dump_dir or DATA_DIR / "dumps" / "positions-v1" / args.month
    lines = args.lines_dir or DATA_DIR / "think" / "lines-v1" / args.month
    out = args.out_dir or DATA_DIR / "blunder" / f"labels-{LABELS_VERSION}" / args.month
    for folder, job in ((dump, "dump_extract"), (lines, "think_lines")):
        if not folder.exists():
            print(f"error: {folder} is missing. Run {job} first.", file=sys.stderr)
            return 1
    manifest = label(dump, lines, out, spill_root=args.spill_root)
    print(f"Blunders: {_rates(manifest)}. {manifest['seconds']} s. Wrote {out}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
