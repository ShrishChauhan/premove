"""Does the engine care about a concept? A remove-the-concept probe, offline (G5g).

Plan: `plans/g5g-concept-relevance.md`, from `plans/research-c1-concept-relevance.md`.
For each labelled G5d finding, add one pawn that removes the concept, and one control pawn far
from it. Relevance is the eval change of the edit minus the change of the control, at a fixed
shallow depth. Specificity (SARFA, Puri et al. 2020) asks whether the edit moves the best
move's value more than the other moves' values. The gate is a ROC AUC against Shrish's
"not meaningful" notes. Method only. No code from the SARFA repo.

Usage:
    uv run --package premove-ml python -m premove_ml.concept_relevance \
        --audit ml/data/sts/label-audit-v1 --engine node_modules/stockfish/bin/stockfish-19-lite-single.js
"""

import argparse
import csv
import json
import math
import re
import sys
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import chess
import chess.engine

from premove_chess import concepts
from premove_ml.audit_ui import fen_of
from premove_ml.label_rounds import _key
from premove_ml.paths import DATA_DIR
from premove_ml.sts_agreement import AUDIT_DIR, _read_csv, findings
from premove_ml.think_lines import ENGINE_JS, engine_info, open_engine

OUT_DIR = DATA_DIR / "sts" / "relevance-v1"
DEPTH = 12
MULTIPV = 3
MATE, CLIP = 10000, 1000
GATE_AUC, KEEP = 0.75, 0.9
KINDS = ("hole", "outpost", "open_file", "half_open_file", "isolated", "backward")
NOT_MEANINGFUL = (
    "not meaningful",
    "irrelevant",
    "minor",
    "no knight",
    "no piece",
    "endgame",
    "rim square",
    "weak pawn",
    "not a hole",
    "not relevant",
    "rank low",
)
"""Note phrases that mark a true finding as not meaningful."""


@dataclass(frozen=True)
class Finding:
    """A concept of `color`. `where` is a square, or a file (0 for a) for the file kinds."""

    kind: str
    color: chess.Color
    where: int


def _rank(square: chess.Square, color: chess.Color) -> int:
    """Relative rank, 0 for the side's back rank."""
    rank = chess.square_rank(square)
    return rank if color == chess.WHITE else 7 - rank


def _square(file: int, rank: int, color: chess.Color) -> chess.Square:
    return chess.square(file, rank if color == chess.WHITE else 7 - rank)


def _beside(file: int) -> list[int]:
    return [f for f in (file - 1, file + 1) if 0 <= f <= 7]


def _file_of(f: Finding) -> int:
    return f.where if f.kind.endswith("file") else chess.square_file(f.where)


def present(board: chess.Board, f: Finding) -> bool:
    """The pawn fact behind the concept holds. Context rules (reach, sparse boards) aside."""
    pawns = board.pieces(chess.PAWN, f.color)
    if f.kind.endswith("file"):
        return not pawns & chess.BB_FILES[f.where]
    file = chess.square_file(f.where)
    if f.kind in ("hole", "outpost"):
        by = f.color if f.kind == "hole" else not f.color
        lower = _rank(f.where, by)
        near = board.pieces(chess.PAWN, by)
        return not any(chess.square_file(s) in _beside(file) and _rank(s, by) < lower for s in near)
    beside = [s for s in pawns if chess.square_file(s) in _beside(file)]
    if f.kind == "isolated":
        return not beside
    return bool(beside) and all(_rank(s, f.color) > _rank(f.where, f.color) for s in beside)


def pawn_color(f: Finding) -> chess.Color:
    """The colour of the pawn that removes the concept."""
    return (not f.color) if f.kind == "outpost" else f.color


def _candidates(f: Finding) -> list[chess.Square]:
    """Squares for the removing pawn, back ranks first. Ranks 2 to 7 only."""
    color = pawn_color(f)
    if f.kind.endswith("file"):
        return [_square(f.where, r, color) for r in range(1, 7)]
    files = _beside(chess.square_file(f.where))
    top = _rank(f.where, color)
    if f.kind in ("hole", "outpost"):
        ranks = list(range(1, min(top, 7)))
    else:
        ranks = [top - 1, top, *range(top - 2, 0, -1)]
    return [_square(x, r, color) for r in ranks if 1 <= r <= 6 for x in files]


def _with_pawn(board: chess.Board, square: chess.Square, color: chess.Color) -> chess.Board | None:
    """The board with one more pawn, or None when the square is taken or the board is invalid."""
    if board.piece_at(square) is not None:
        return None
    out = board.copy(stack=False)
    out.set_piece_at(square, chess.Piece(chess.PAWN, color))
    out.ep_square = None
    if not out.is_valid() or not any(out.legal_moves):
        return None
    return out


def edit(board: chess.Board, f: Finding) -> chess.Board | None:
    """The first valid board with one pawn that removes the concept, else None."""
    for square in _candidates(f):
        out = _with_pawn(board, square, pawn_color(f))
        if out is not None and not present(out, f):
            return out
    return None


def detected(board: chess.Board) -> set[Finding]:
    """Every finding of the six kinds that the detectors report."""
    out = {Finding("hole", h.color, h.square) for h in concepts.holes(board)}
    out |= {Finding("outpost", o.color, o.square) for o in concepts.outposts(board)}
    out |= {Finding("open_file", s.color, s.file) for s in concepts.usable_open_files(board)}
    out |= {
        Finding("half_open_file", h.color, h.file) for h in concepts.usable_half_open_files(board)
    }
    out |= {Finding("isolated", p.color, p.square) for p in concepts.isolated_pawns(board)}
    out |= {Finding("backward", p.color, p.square) for p in concepts.backward_pawns(board)}
    return out


def control(board: chess.Board, f: Finding) -> chess.Board | None:
    """The same pawn two or more files away. Fewest changed findings, far files, back first."""
    color, file = pawn_color(f), _file_of(f)
    before = detected(board)
    best: tuple[tuple[int, int, int], chess.Board] | None = None
    for x in range(8):
        for r in range(1, 7):
            if abs(x - file) < 2:
                continue
            out = _with_pawn(board, _square(x, r, color), color)
            if out is None or not present(out, f):
                continue
            after = detected(out)
            if f in before and f not in after:
                continue
            key = (len(before ^ after), -abs(x - file), r)
            if best is None or key < best[0]:
                best = (key, out)
    return best[1] if best else None


def auc(pos: Sequence[float], neg: Sequence[float]) -> float:
    """ROC AUC by average ranks: the chance a positive outscores a negative, ties half."""
    values = sorted([(v, 1) for v in pos] + [(v, 0) for v in neg])
    rank_sum, i = 0.0, 0
    while i < len(values):
        j = i
        while j < len(values) and values[j][0] == values[i][0]:
            j += 1
        mean = (i + 1 + j) / 2
        rank_sum += mean * sum(label for _, label in values[i:j])
        i = j
    n, m = len(pos), len(neg)
    return (rank_sum - n * (n + 1) / 2) / (n * m)


def threshold(meaningful: Sequence[float], keep: float = KEEP) -> float:
    """The highest value that keeps `keep` or more of the meaningful findings."""
    ordered = sorted(meaningful)
    return ordered[len(ordered) - math.ceil(keep * len(ordered))]


def specificity(changes: Sequence[float]) -> float | None:
    """abs(change of the best move) minus the mean abs(change) of the others. Best first."""
    if len(changes) < 2:
        return None
    rest = [abs(c) for c in changes[1:]]
    return abs(changes[0]) - sum(rest) / len(rest)


def not_meaningful(note: str) -> bool:
    """The note marks a true finding as not meaningful."""
    return any(p in note.lower() for p in NOT_MEANINGFUL)


def parse_claim(board: chess.Board, kind: str, text: str) -> Finding:
    """The side, square or file a claim names. A claim with no side takes the side to move."""
    color = {"White": chess.WHITE, "Black": chess.BLACK}.get(text.split()[0], board.turn)
    if kind.endswith("file"):
        return Finding(kind, color, chess.FILE_NAMES.index(text.split()[-1]))
    found = re.search(r"\b[a-h][1-8]\b", text)
    if not found:
        raise ValueError(f"No square in claim: {text}")
    return Finding(kind, color, chess.parse_square(found.group(0)))


def labelled(audit: Path) -> dict[str, list[dict[str, Any]]]:
    """Correct claims of the six kinds by FEN, with meaning and whether detectors still report it."""
    path = audit / "audit-notes.json"
    notes = json.loads(path.read_text("utf-8")) if path.exists() else {}
    by_fen: dict[str, list[dict[str, Any]]] = {}
    current: dict[str, set[tuple[str, str, str]]] = {}
    for row in _read_csv(audit / "audit-claims.csv"):
        if row["kind"] not in KINDS or row["your_verdict"] != "correct":
            continue
        fen = fen_of(row["analysis_url"])
        if fen not in current:
            url = row["analysis_url"]
            current[fen] = {_key(url, k, t) for k, t in findings(chess.Board(fen))}
        by_fen.setdefault(fen, []).append(
            {
                "fen": fen,
                "kind": row["kind"],
                "claim": row["claim"],
                "finding": parse_claim(chess.Board(fen), row["kind"], row["claim"]),
                "meaningful": not not_meaningful(notes.get(f"claim-{row['audit_id']}", "")),
                "current": _key(row["analysis_url"], row["kind"], row["claim"]) in current[fen],
            }
        )
    return by_fen


Search = list[tuple[chess.Move, float]]


def search(
    engine: chess.engine.SimpleEngine,
    board: chess.Board,
    multipv: int = 1,
    moves: list[chess.Move] | None = None,
) -> Search:
    """Moves and values from the mover's view, best first. A new game clears the hash."""
    limit = chess.engine.Limit(depth=DEPTH)
    infos = engine.analyse(board, limit, multipv=multipv, root_moves=moves, game=object())
    out = []
    for info in infos:
        if info.get("pv") and "score" in info:
            cp = info["score"].pov(board.turn).score(mate_score=MATE)
            out.append((info["pv"][0], float(max(-CLIP, min(CLIP, cp)))))
    return out


def measure(engine: chess.engine.SimpleEngine, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Score every labelled finding of one position."""
    board = chess.Board(items[0]["fen"])
    top = search(engine, board, MULTIPV)
    rows = []
    for item in items:
        f: Finding = item["finding"]
        sign = 1 if f.color == board.turn else -1
        row = {k: v for k, v in item.items() if k != "finding"}
        edited, kept = edit(board, f), control(board, f)
        row["skipped"] = "no edit" if edited is None else "no control" if kept is None else ""
        if edited is None or kept is None:
            rows.append(row)
            continue
        e, c = search(engine, edited), search(engine, kept)
        row["real"] = sign * top[0][1]
        row["edited"], row["control"] = sign * e[0][1], sign * c[0][1]
        row["relevance"] = row["control"] - row["edited"]
        moves = [m for m, _ in top if m in edited.legal_moves and m in kept.legal_moves]
        if moves and moves[0] == top[0][0] and len(moves) >= 2:
            ve = dict(search(engine, edited, len(moves), moves))
            vc = dict(search(engine, kept, len(moves), moves))
            row["specificity"] = specificity([vc[m] - ve[m] for m in moves if m in ve and m in vc])
        rows.append(row)
    return rows


def block(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """AUC, threshold and removed count for one sample of scored rows."""
    pos = [abs(r["relevance"]) for r in rows if r["meaningful"]]
    neg = [abs(r["relevance"]) for r in rows if not r["meaningful"]]
    if not pos or not neg:
        return {"meaningful": len(pos), "not_meaningful": len(neg)}
    cut = threshold(pos)
    spec = [r for r in rows if r.get("specificity") is not None]
    sp = [r["specificity"] for r in spec if r["meaningful"]]
    sn = [r["specificity"] for r in spec if not r["meaningful"]]
    return {
        "meaningful": len(pos),
        "not_meaningful": len(neg),
        "auc": round(auc(pos, neg), 3),
        "threshold_cp": cut,
        "meaningful_kept": sum(v >= cut for v in pos),
        "not_meaningful_removed": sum(v < cut for v in neg),
        "specificity_auc": round(auc(sp, sn), 3) if sp and sn else None,
        "specificity_n": [len(sp), len(sn)],
    }


def summarize(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Primary sample (gated), the still-reported subset, per kind, and skips."""
    scored = [r for r in rows if not r["skipped"]]
    primary = block(scored)
    passed = primary.get("auc", 0) >= GATE_AUC and primary.get("not_meaningful_removed", 0) >= 1
    return {
        "primary": primary,
        "still_reported": block([r for r in scored if r["current"]]),
        "kinds": {k: block([r for r in scored if r["kind"] == k]) for k in KINDS},
        "skipped": {s: sum(r["skipped"] == s for r in rows) for s in ("no edit", "no control")},
        "gate": "pass" if passed else "fail",
    }


FIELDS = ["fen", "kind", "claim", "meaningful", "current", "skipped", "real", "edited"]
FIELDS += ["control", "relevance", "specificity"]


def run(
    by_fen: dict[str, list[dict[str, Any]]],
    factory: Callable[[], chess.engine.SimpleEngine],
    workers: int,
) -> list[dict[str, Any]]:
    """Measure every position with up to `workers` engines, one chunk each."""
    groups = list(by_fen.values())
    chunks = [groups[i::workers] for i in range(workers)]

    def work(chunk: list[list[dict[str, Any]]]) -> list[dict[str, Any]]:
        engine = factory()
        try:
            return [row for items in chunk for row in measure(engine, items)]
        finally:
            engine.quit()

    with ThreadPoolExecutor(workers) as pool:
        return [row for part in pool.map(work, chunks) for row in part]


def main(argv: Sequence[str] | None = None) -> int:
    """Run the probe on the G5d labels and write rows and the summary."""
    p = argparse.ArgumentParser(
        prog="premove_ml.concept_relevance", description=__doc__.split("\n")[0]
    )
    p.add_argument("--audit", type=Path, default=AUDIT_DIR, help="G5d audit folder, read only.")
    p.add_argument("--engine", type=Path, default=ENGINE_JS, help="stockfish-19-lite-single.js")
    p.add_argument("--node", default="node")
    p.add_argument("--out", type=Path, default=OUT_DIR)
    p.add_argument("--workers", type=int, default=2, choices=(1, 2))
    p.add_argument("--limit", type=int, help="First N positions only.")
    args = p.parse_args(argv)
    if not args.engine.exists():
        print(f"error: no engine at {args.engine}.", file=sys.stderr)
        return 1
    by_fen = labelled(args.audit)
    if args.limit:
        by_fen = dict(list(by_fen.items())[: args.limit])
    start = time.monotonic()
    rows = run(by_fen, lambda: open_engine(args.node, args.engine), args.workers)
    summary = summarize(rows)
    summary |= {
        "positions": len(by_fen),
        "findings": len(rows),
        "depth": DEPTH,
        "seconds": round(time.monotonic() - start, 1),
        "engine": engine_info(args.node, args.engine),
    }
    folder = (
        args.out if not args.limit else args.out.with_name(f"{args.out.name}-limit{args.limit}")
    )
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "rows.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, FIELDS, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    text = json.dumps(summary, indent=2) + "\n"
    (folder / "summary.json").write_text(text, "utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
