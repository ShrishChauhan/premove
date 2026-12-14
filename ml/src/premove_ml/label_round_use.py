"""Label round 2 on new dump positions, with engine use scores for each finding (G5l).

Plan: `plans/g5l-label-round-2.md`. Positions come from the dump as `contrast_pairs` reads it,
without the G5d set. Claude labels every finding (`label_rounds.auto_label`). The G5j use score
marks findings no engine line uses. Shrish's sample leans on those for the square and file kinds.
Claude's own board reading of the square and file findings goes in `review.json` by label id,
as "meaningful: reason" or "not meaningful: reason". A rerun reads it and the cached lines.

Usage:
    uv run --package premove-ml python -m premove_ml.label_round_use --dump <dumps/positions-v2> \
        --engine <node_modules/stockfish/bin/stockfish-19-lite-single.js> --out <label-round-2>
"""

import argparse
import json
import random
import sys
import time
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import chess
import chess.engine

from premove_ml.audit_ui import fen_of
from premove_ml.concept_relevance import DEPTH, KINDS, MULTIPV, Finding, parse_claim
from premove_ml.concept_use import use_score
from premove_ml.contrast_pairs import DUMP_DIR, ROWS, load_positions
from premove_ml.label_rounds import LABEL_FIELDS, SQUARE_FILE, _write_json, auto_label, write_sample
from premove_ml.paths import DATA_DIR
from premove_ml.sts_agreement import SHEET_MONTH, _read_csv, _sheet_fens, _write_csv
from premove_ml.think_lines import ENGINE_JS, engine_info, open_engine

OUT_DIR = DATA_DIR / "label-round-2"
SEED, POSITIONS, SIZE, ROUND = 12, 50, 40, 2
FIELDS = [*LABEL_FIELDS, "use", "heuristic"]
LINES = "lines.json"
REVIEW = "review.json"


def finding_of(board: chess.Board, kind: str, text: str) -> Finding | None:
    """The finding the use test reads, or None for a kind with no use rule."""
    if kind == "lever":
        color = text.startswith("White")
        return Finding(kind, color, chess.parse_square(text.split("-")[-1]))
    return parse_claim(board, kind, text) if kind in KINDS else None


def scores(
    board: chess.Board, lines: Sequence[Sequence[chess.Move]], rows: Sequence[Mapping[str, str]]
) -> list[str]:
    """The use score of each row as text, empty for kinds with no use rule."""
    out = []
    for row in rows:
        f = finding_of(board, row["kind"], row["claim"])
        out.append("" if f is None else f"{round(use_score(board, lines, f), 3):g}")
    return out


def round_fens(dump: Path, month: str, count: int, seed: int) -> list[str]:
    """`count` dump positions in seeded order, none from the G5d set."""
    skip = set(_sheet_fens(month, dump))
    fens = [fen for fen, *_ in load_positions(dump, month, ROWS) if fen not in skip]
    random.Random(seed).shuffle(fens)
    return fens[:count]


def engine_lines(
    fens: Sequence[str], factory: Callable[[], chess.engine.SimpleEngine], workers: int
) -> dict[str, list[list[str]]]:
    """The best `MULTIPV` lines at depth `DEPTH` for each position, as UCI moves."""
    chunks = [list(fens[i::workers]) for i in range(workers)]

    def work(chunk: list[str]) -> dict[str, list[list[str]]]:
        engine, out = factory(), {}
        try:
            for fen in chunk:
                limit = chess.engine.Limit(depth=DEPTH)
                infos = engine.analyse(chess.Board(fen), limit, multipv=MULTIPV, game=object())
                out[fen] = [[m.uci() for m in i["pv"]] for i in infos if i.get("pv")]
        finally:
            engine.quit()
        return out

    with ThreadPoolExecutor(workers) as pool:
        return {k: v for part in pool.map(work, chunks) for k, v in part.items()}


def summary(rows: Sequence[Mapping[str, str]], review: Mapping[str, str]) -> dict[str, Any]:
    """Counts by kind: findings, heuristic not meaningful, use 0, and Claude's reading."""
    kinds = sorted({r["kind"] for r in rows})
    mine = [r for r in rows if r["id"] in review]

    def count(test: Callable[[Mapping[str, str]], bool], among: Sequence[Mapping[str, str]]) -> Any:
        return {k: n for k, n in sorted(Counter(r["kind"] for r in among if test(r)).items())}

    return {
        "positions": len({r["analysis_url"] for r in rows}),
        "findings": len(rows),
        "by_kind": count(lambda r: True, rows),
        "kinds": len(kinds),
        "incorrect": sum(r["verdict"] != "correct" for r in rows),
        "unsure": sum(r["confidence"] == "unsure" for r in rows),
        "heuristic_not_meaningful": count(lambda r: r["heuristic"] == "not meaningful", rows),
        "use_zero": count(lambda r: r["use"] == "0", rows),
        "use_scored": count(lambda r: r["use"] != "", rows),
        "reviewed": len(mine),
        "reading_not_meaningful": count(lambda r: r["meaning"] == "not meaningful", mine),
        "reading_not_meaningful_total": sum(r["meaning"] == "not meaningful" for r in mine),
        "reading_not_meaningful_use_zero": sum(
            r["meaning"] == "not meaningful" and r["use"] == "0" for r in mine
        ),
        "reading_overrules_heuristic": sum(r["meaning"] != r["heuristic"] for r in mine),
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Build the round folder: labels with use scores, Claude's reading and the audit sample."""
    p = argparse.ArgumentParser(
        prog="premove_ml.label_round_use", description=__doc__.split("\n")[0]
    )
    p.add_argument("--dump", type=Path, default=DUMP_DIR, help="positions-v2 dump folder.")
    p.add_argument("--month", default=SHEET_MONTH)
    p.add_argument("--engine", type=Path, default=ENGINE_JS, help="stockfish-19-lite-single.js")
    p.add_argument("--node", default="node")
    p.add_argument("--out", type=Path, default=OUT_DIR)
    p.add_argument("--positions", type=int, default=POSITIONS)
    p.add_argument("--seed", type=int, default=SEED)
    p.add_argument("--size", type=int, default=SIZE, help="Items in Shrish's sample.")
    p.add_argument("--workers", type=int, default=2, choices=(1, 2))
    args = p.parse_args(argv)
    if not args.engine.exists():
        print(f"error: no engine at {args.engine}.", file=sys.stderr)
        return 1
    start = time.monotonic()
    args.out.mkdir(parents=True, exist_ok=True)
    fens = round_fens(args.dump, args.month, args.positions, args.seed)
    cache = args.out / LINES
    known = json.loads(cache.read_text("utf-8")) if cache.exists() else {}
    missing = [f for f in fens if f not in known]
    if missing:
        known |= engine_lines(missing, lambda: open_engine(args.node, args.engine), args.workers)
        _write_json(cache, known)
    path = args.out / REVIEW
    review = json.loads(path.read_text("utf-8")) if path.exists() else {}
    rows = auto_label(fens)
    by_fen: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        by_fen.setdefault(fen_of(row["analysis_url"]), []).append(row)
    for fen, mine in by_fen.items():
        board = chess.Board(fen)
        lines = [[chess.Move.from_uci(m) for m in pv] for pv in known[fen]]
        for row, use in zip(mine, scores(board, lines, mine), strict=True):
            row["use"], row["heuristic"] = use, row["meaning"]
            if row["id"] in review and row["kind"] in SQUARE_FILE:
                row["meaning"] = review[row["id"]].partition(":")[0].strip()
    _write_csv(args.out / "labels.csv", FIELDS, rows)
    n = write_sample(
        _read_csv(args.out / "labels.csv"), args.out / "audit", args.seed, ROUND, args.size
    )
    picked = _read_csv(args.out / "audit" / "audit-claims.csv")
    result = summary(rows, review) | {
        "sample": n,
        "sample_by_kind": dict(sorted(Counter(r["kind"] for r in picked).items())),
        "sample_use_zero_square_file": sum(
            r["kind"] in SQUARE_FILE and r["use"] == "0"
            for r in rows
            if r["id"] in {x["audit_id"] for x in picked}
        ),
        "seed": args.seed,
        "depth": DEPTH,
        "multipv": MULTIPV,
        "seconds": round(time.monotonic() - start, 1),
        "engine": engine_info(args.node, args.engine),
    }
    _write_json(args.out / "summary.json", result)
    print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
