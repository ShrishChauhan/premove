"""Does the engine's line use the concept? A use test for findings and levers, offline (G5j).

Plan: `plans/g5j-concept-use.md`, from `plans/research-c3-concept-use.md`.
A line uses a finding when the side that gains from it does the concept's action within 10
plies: a piece lands on a hole or outpost, a rook or queen goes to the file, the other side hits
a weak pawn, or the lever push is played. The use score weights the 3 best lines 3, 2 and 1.
The gate is a ROC AUC against Shrish's "not meaningful" notes, with a piece-count baseline.

Usage:
    uv run --package premove-ml python -m premove_ml.concept_use \
        --audit ml/data/sts/label-audit-v1 --engine node_modules/stockfish/bin/stockfish-19-lite-single.js
"""

import argparse
import csv
import json
import sys
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import chess
import chess.engine

from premove_chess import concepts
from premove_ml.concept_relevance import (
    DEPTH,
    KINDS,
    MULTIPV,
    Finding,
    _file_of,
    _square,
    _with_pawn,
    auc,
    detected,
    edit,
    labelled,
    pawn_color,
    present,
    search,
    threshold,
)
from premove_ml.paths import DATA_DIR
from premove_ml.sts_agreement import AUDIT_DIR
from premove_ml.think_lines import ENGINE_JS, engine_info, open_engine

OUT_DIR = DATA_DIR / "sts" / "concept-use-v1"
PLIES = 10
WEIGHTS = (3, 2, 1)
CONTROLS = 4
GATE_AUC, GATE_MARGIN, GATE_REMOVED = 0.75, 0.05, 8


def beneficiary(f: Finding) -> chess.Color | None:
    """The side that gains from the finding. None for an open file: either side may use it."""
    if f.kind == "open_file":
        return None
    if f.kind in ("hole", "isolated", "backward"):
        return not f.color
    return f.color


def _acts(board: chess.Board, move: chess.Move, f: Finding) -> bool:
    """The move, about to be played on `board`, does the concept's action."""
    piece = board.piece_at(move.from_square)
    if piece is None:
        return False
    to = move.to_square
    if f.kind in ("hole", "outpost"):
        return piece.piece_type != chess.PAWN and to == f.where
    if f.kind.endswith("file"):
        return piece.piece_type in (chess.ROOK, chess.QUEEN) and chess.square_file(to) == f.where
    if f.kind == "lever":
        same_file = chess.square_file(move.from_square) == chess.square_file(to)
        return piece.piece_type == chess.PAWN and to == f.where and same_file
    stop = f.where + (8 if f.color == chess.WHITE else -8)
    if to in (f.where, stop):
        return True
    after = board.copy(stack=False)
    after.push(move)
    return f.where in after.attacks(to)


def uses(board: chess.Board, pv: Sequence[chess.Move], f: Finding, plies: int = PLIES) -> bool:
    """The first `plies` moves of the line hold the concept's action by the side that gains."""
    side, weak = beneficiary(f), f.kind in ("isolated", "backward")
    b = board.copy(stack=False)
    for move in pv[:plies]:
        if weak and b.piece_at(f.where) != chess.Piece(chess.PAWN, f.color):
            return False
        if (side is None or b.turn == side) and _acts(b, move, f):
            return True
        b.push(move)
    return False


def use_score(board: chess.Board, lines: Sequence[Sequence[chess.Move]], f: Finding) -> float:
    """Weighted share of the lines that use the finding. Weights 3, 2, 1 by line order."""
    pairs = list(zip(WEIGHTS, lines, strict=False))
    total = sum(w for w, _ in pairs)
    return sum(w for w, pv in pairs if uses(board, pv, f)) / total if total else 0.0


def controls(board: chess.Board, f: Finding, n: int = CONTROLS) -> list[chess.Board]:
    """Up to `n` control pawns, one per far file, each the best G5g control square on its file."""
    color, file = pawn_color(f), _file_of(f)
    before = detected(board)
    best: dict[int, tuple[tuple[int, int, int], chess.Board]] = {}
    for x in range(8):
        if abs(x - file) < 2:
            continue
        for r in range(1, 7):
            out = _with_pawn(board, _square(x, r, color), color)
            if out is None or not present(out, f):
                continue
            after = detected(out)
            if f in before and f not in after:
                continue
            key = (len(before ^ after), -abs(x - file), r)
            if x not in best or key < best[x][0]:
                best[x] = (key, out)
    return [out for _, out in sorted(best.values(), key=lambda kb: kb[0])[:n]]


def control_rank(change: float, others: Sequence[float]) -> float:
    """Share of control changes smaller than the concept edit's change, ties half."""
    return sum(1.0 if c < change else 0.5 if c == change else 0.0 for c in others) / len(others)


def center(f: Finding) -> int:
    """1 for a square on c3 to f6, or a file c to f."""
    if f.kind.endswith("file"):
        return int(2 <= f.where <= 5)
    return int(2 <= chess.square_file(f.where) <= 5 and 2 <= chess.square_rank(f.where) <= 5)


def _change(engine: chess.engine.SimpleEngine, board: chess.Board, real: float) -> float | None:
    found = search(engine, board)
    return abs(found[0][1] - real) if found else None


def measure(
    engine: chess.engine.SimpleEngine, items: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Use score, controls and baselines for each labelled finding of one position, plus levers."""
    fen = items[0]["fen"]
    board = chess.Board(fen)
    limit = chess.engine.Limit(depth=DEPTH)
    infos = engine.analyse(board, limit, multipv=MULTIPV, game=object())
    lines = [info["pv"] for info in infos if info.get("pv")]
    real = search(engine, board)[0][1]
    rows = []
    for item in items:
        f: Finding = item["finding"]
        row = {k: v for k, v in item.items() if k != "finding"}
        row |= {"use": use_score(board, lines, f), "pieces": len(board.piece_map())}
        row["center"] = center(f)
        edited, kept = edit(board, f), controls(board, f)
        row["edit"] = edited is not None
        if edited is not None and len(kept) >= 2:
            mine = _change(engine, edited, real)
            others = [c for c in (_change(engine, k, real) for k in kept) if c is not None]
            if mine is not None and others:
                row["control_rank"] = control_rank(mine, others)
        rows.append(row)
    found = {Finding("lever", lv.color, lv.to) for lv in concepts.levers(board)}
    levers = [
        {"fen": fen, "color": "white" if f.color else "black", "to": chess.square_name(f.where)}
        | {"use": use_score(board, lines, f)}
        for f in sorted(found, key=lambda x: (x.color, x.where))
    ]
    return rows, levers


def block(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Use score AUC, baselines, the 90% keep threshold and its removed count for one sample."""
    pos = [r["use"] for r in rows if r["meaningful"]]
    neg = [r["use"] for r in rows if not r["meaningful"]]
    out: dict[str, Any] = {"meaningful": len(pos), "not_meaningful": len(neg)}
    if not pos or not neg:
        return out
    cut = threshold(pos)
    out |= {"auc": round(auc(pos, neg), 3), "threshold": round(cut, 3)}
    out["not_meaningful_removed"] = sum(v < cut for v in neg)
    out["use_zero"] = [sum(v == 0 for v in pos), sum(v == 0 for v in neg)]
    for key in ("pieces", "center", "control_rank"):
        p = [r[key] for r in rows if r["meaningful"] and key in r]
        n = [r[key] for r in rows if not r["meaningful"] and key in r]
        out[f"{key}_auc"] = round(auc(p, n), 3) if p and n else None
    out["control_rank_n"] = [
        sum("control_rank" in r for r in rows if r["meaningful"] == m) for m in (True, False)
    ]
    return out


def summarize(rows: Sequence[dict[str, Any]], levers: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """The gated sample (G5g claims with an edit), its still-reported part, per kind, levers."""
    all_rows, rows = rows, [r for r in rows if r["edit"]]
    primary = block(rows)
    margin = primary.get("auc", 0) - (primary.get("pieces_auc") or 0)
    passed = (
        primary.get("auc", 0) >= GATE_AUC
        and margin >= GATE_MARGIN
        and primary.get("not_meaningful_removed", 0) >= GATE_REMOVED
    )
    zero = sum(lv["use"] == 0 for lv in levers)
    return {
        "primary": primary,
        "margin_over_pieces": round(margin, 3),
        "still_reported": block([r for r in rows if r["current"]]),
        "kinds": {k: block([r for r in rows if r["kind"] == k]) for k in KINDS},
        "all_claims": block(all_rows),
        "levers": {"count": len(levers), "use_zero": zero},
        "gate": "pass" if passed else "fail",
    }


def run(
    by_fen: dict[str, list[dict[str, Any]]],
    factory: Callable[[], chess.engine.SimpleEngine],
    workers: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Measure every position with up to `workers` engines, one chunk each."""
    groups = list(by_fen.values())
    chunks = [groups[i::workers] for i in range(workers)]

    def work(chunk: list[list[dict[str, Any]]]) -> list[tuple[list[Any], list[Any]]]:
        engine = factory()
        try:
            return [measure(engine, items) for items in chunk]
        finally:
            engine.quit()

    with ThreadPoolExecutor(workers) as pool:
        parts = [p for part in pool.map(work, chunks) for p in part]
    return [r for rows, _ in parts for r in rows], [lv for _, levers in parts for lv in levers]


def _write(path: Path, rows: Sequence[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        fields = list(dict.fromkeys(k for r in rows for k in r))
        writer = csv.DictWriter(fh, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the use test twice on the G5d labels. The gate reads run 1."""
    p = argparse.ArgumentParser(prog="premove_ml.concept_use", description=__doc__.split("\n")[0])
    p.add_argument("--audit", type=Path, default=AUDIT_DIR, help="G5d audit folder, read only.")
    p.add_argument("--engine", type=Path, default=ENGINE_JS, help="stockfish-19-lite-single.js")
    p.add_argument("--node", default="node")
    p.add_argument("--out", type=Path, default=OUT_DIR)
    p.add_argument("--workers", type=int, default=2, choices=(1, 2))
    p.add_argument("--runs", type=int, default=2, choices=(1, 2))
    p.add_argument("--limit", type=int, help="First N positions only.")
    args = p.parse_args(argv)
    if not args.engine.exists():
        print(f"error: no engine at {args.engine}.", file=sys.stderr)
        return 1
    by_fen = labelled(args.audit)
    if args.limit:
        by_fen = dict(list(by_fen.items())[: args.limit])
    start = time.monotonic()
    runs = [run(by_fen, lambda: open_engine(args.node, args.engine), args.workers)]
    if args.runs == 2:
        runs.append(run(by_fen, lambda: open_engine(args.node, args.engine), args.workers))
    rows, levers = runs[0]
    summary = summarize(rows, levers)
    if len(runs) == 2:
        again = summarize(*runs[1])
        summary["run_2"] = {"auc": again["primary"].get("auc"), "gate": again["gate"]}
        summary["use_changed"] = sum(
            a["use"] != b["use"] for a, b in zip(rows, runs[1][0], strict=True)
        )
    summary |= {
        "positions": len(by_fen),
        "findings": len(rows),
        "depth": DEPTH,
        "multipv": MULTIPV,
        "plies": PLIES,
        "seconds": round(time.monotonic() - start, 1),
        "engine": engine_info(args.node, args.engine),
    }
    folder = (
        args.out if not args.limit else args.out.with_name(f"{args.out.name}-limit{args.limit}")
    )
    folder.mkdir(parents=True, exist_ok=True)
    _write(folder / "rows.csv", rows)
    _write(folder / "levers.csv", levers)
    text = json.dumps(summary, indent=2) + "\n"
    (folder / "summary.json").write_text(text, "utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
