"""Safe reach checks against labels and the engine, offline (G5i).

Plan: `plans/g5i-safe-reach.md`, from `plans/research-c4-safe-reach.md`. Its four gates are
fixed there: Shrish's pairs, no over-pruning, the engine route check, STS3 and G5d labels.

Usage:
    uv run --package premove-ml python -m premove_ml.safe_reach_check --pairs <contrast-pairs-v1>
        --labels <sts/label-audit-v1> --dump <dumps/positions-v2>
"""

import argparse
import json
import random
import re
import sys
from collections import Counter
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from unittest import mock

import chess
import chess.engine

from premove_chess import concepts
from premove_ml import sts_agreement
from premove_ml.concept_relevance import labelled, search
from premove_ml.contrast_pairs import _found, grade, load_positions
from premove_ml.paths import DATA_DIR
from premove_ml.sts_agreement import EPD, SHEET_MONTH, _read_csv, parse_line, position_row
from premove_ml.think_lines import ENGINE_JS, open_engine

OUT_DIR = DATA_DIR / "safe-reach-v1"
SAMPLE, SEED, ROWS, DROP_CP, WORKERS = 200, 1, 3000, 150, 2
GATE_KEEP, GATE_AGREE, GATE_DROPS = 0.9, 0.85, 1
CLAIM = re.compile(r"Claude: position \d matters, (clear|unclear)")


def regrade(folder: Path) -> list[dict[str, Any]]:
    """Each audited pair: Shrish's and Claude's answers, and grades by reach and safe reach."""
    pairs = {r["id"]: r for r in _read_csv(folder / "pairs.csv")}
    hidden = json.loads((folder / "audit" / "audit-hidden.json").read_text("utf-8"))
    out = []
    for row in _read_csv(folder / "audit" / "audit-claims.csv"):
        pair, found = pairs[row["audit_id"]], CLAIM.search(hidden[f"claim-{row['audit_id']}"])
        item = {"id": int(row["audit_id"]), "kind": pair["kind"], "shrish": row["your_verdict"]}
        item["claude"] = found.group(1) if found else ""
        for tag in ("a", "b"):
            board, text = chess.Board(pair[f"{tag}_fen"]), pair[f"{tag}_text"]
            for safe, name in ((False, "reach"), (True, "safe")):
                reach = {t: r for _, t, r in _found(board, safe)}[text]
                item[f"{tag}_{name}"] = reach
                item[f"{tag}_{name}_grade"] = grade(board, pair["kind"], text, reach)[0]
        item["regraded"] = any(item[f"{t}_reach_grade"] != item[f"{t}_safe_grade"] for t in "ab")
        out.append(item)
    return sorted(out, key=lambda x: x["id"])


def label_drops(folder: Path) -> dict[str, Any]:
    """G5d holes and outposts the detectors report: kept at reach 2 by plain and safe reach."""
    kept: Counter[str] = Counter()
    for f in (f for items in labelled(folder).values() for f in items):
        if f["kind"] not in ("hole", "outpost") or not f["current"]:
            continue
        board, where = chess.Board(f["fen"]), f["finding"].where
        mover, sense = f["finding"].color ^ (f["kind"] == "hole"), "not " * (not f["meaningful"])
        for name, safe in (("reach", False), ("safe", True)):
            reach = concepts.square_reach(board, mover, where, safe)
            kept[f"{sense}meaningful {name}"] += reach is not None and reach <= 2
        kept[f"{sense}meaningful labelled"] += 1
    drops = kept["meaningful reach"] - kept["meaningful safe"]
    return {"kept": dict(kept), "new_meaningful_drops": drops, "gate": drops <= GATE_DROPS}


def _safe_route(board: chess.Board, move: chess.Move) -> bool:
    mine = (move.from_square, move.to_square, board.turn)
    return any((r.square, r.to, r.color) == mine for r in concepts.knight_routes(board, True))


def sts3(epd: Path = EPD) -> dict[str, Any]:
    """STS3 rates with plain and with safe knight routes."""
    lines = [ln for ln in epd.read_text("utf-8").splitlines() if ln.strip()]
    positions = [p for p in map(parse_line, lines) if p.theme == "STS3"]
    out = {"reach": sts_agreement.theme_rates([position_row(p) for p in positions])["STS3"]}
    with mock.patch.dict(sts_agreement.MOVE_GAINS, {"STS3": _safe_route}):
        out["safe"] = sts_agreement.theme_rates([position_row(p) for p in positions])["STS3"]
    return out


def _reach(board: chess.Board, s: chess.Square, targets: int, safe: bool) -> int | None:
    piece = board.piece_at(s)
    if piece is None:
        return None
    return concepts._piece_reach(board, s, piece.piece_type, piece.color, targets, safe)


def route(board: chess.Board, start: chess.Square, targets: int, safe: bool) -> list[chess.Move]:
    """One shortest route of the piece on `start` to `targets`, by reach or by safe reach.

    Empty when there is none.
    """
    left, moves, here = _reach(board, start, targets, safe), [], start
    while left:
        piece, color = board.piece_type_at(here) or chess.PAWN, bool(board.color_at(here))
        reachable = concepts._moves(piece, here, board.occupied & ~chess.BB_SQUARES[here])
        for t in chess.scan_forward(reachable & ~board.occupied_co[color]):
            after = board.copy(stack=False)
            after.set_piece_at(t, after.remove_piece_at(here))
            if safe and not concepts._arrives_safely(board, here, t):
                continue
            if left == 1 and chess.BB_SQUARES[t] & targets:
                break
            stop = not board.piece_at(t) and (safe or concepts._safe(board, t, color))
            if left > 1 and stop and _reach(after, t, targets, safe) == left - 1:
                break
        else:
            return []
        moves.append(chess.Move(here, t))
        board, here, left = after, t, left - 1
    return moves


def _targets(board: chess.Board, kind: str, text: str) -> tuple[bool, int, list[int]]:
    """The side that moves, the target squares, and its pieces that count, kings out."""
    color = text.startswith("White")
    mover = color if kind in ("outpost", "open_file", "half_open_file") else not color
    heavy = board.pieces(chess.ROOK, mover) | board.pieces(chess.QUEEN, mover)
    if kind.endswith("file"):
        return mover, chess.BB_FILES[chess.FILE_NAMES.index(text.split()[-1])], list(heavy)
    square = chess.parse_square(re.findall(r"\b[a-h][1-8]\b", text)[0])
    light = bool(chess.BB_SQUARES[square] & chess.BB_LIGHT_SQUARES)
    shade = chess.BB_LIGHT_SQUARES if light else chess.BB_DARK_SQUARES
    pieces = board.pieces(chess.KNIGHT, mover) | (board.pieces(chess.BISHOP, mover) & shade)
    pieces |= heavy if kind in ("isolated", "backward") else chess.SquareSet()
    return mover, chess.BB_SQUARES[square], list(pieces)


def finding_route(board: chess.Board, kind: str, text: str) -> dict[str, Any] | None:
    """Reach 1 to 3 by a piece other than the king: SEE's verdict and the route to test.

    `unsafe_at` says where SEE finds the loss: on the last square, or on a stop only.
    """
    mover, targets, pieces = _targets(board, kind, text)
    by = {safe: {s: _reach(board, s, targets, safe) for s in pieces} for safe in (False, True)}
    known = [r for r in by[False].values() if r]
    if not known:
        return None
    reach = min(known)
    see_safe = reach in by[True].values()
    start = next(s for s in pieces if by[see_safe][s] == reach)
    moves = route(board, start, targets, see_safe)
    if not moves:
        return None
    last = concepts._arrives_safely(board, start, moves[-1].to_square)
    unsafe_at = "safe" if see_safe else "unsafe on a stop" if last else "unsafe on arrival"
    found = {"kind": kind, "text": text, "reach": reach, "see_safe": see_safe}
    return found | {"unsafe_at": unsafe_at, "mover": mover, "moves": moves}


def boards(
    board: chess.Board, mover: chess.Color, moves: Sequence[chess.Move]
) -> tuple[chess.Board, chess.Board] | None:
    """The start and the end of the route, the opponent to move in both. None when illegal."""
    start, end = board.copy(stack=False), board.copy(stack=False)
    if board.is_check():
        return None
    (start if board.turn == mover else end).push(chess.Move.null())
    for i, move in enumerate(moves):
        if not end.is_legal(move):
            return None
        end.push(move)
        if i < len(moves) - 1:
            if end.is_check():
                return None
            end.push(chess.Move.null())
    return start, end


def sample(dump: Path, month: str, rows: int, size: int = SAMPLE) -> list[dict[str, Any]]:
    """`size` playable reach findings from the dump positions, in a seeded order."""
    fens = [fen for fen, *_ in load_positions(dump, month, rows)]
    items = [(f, k, t) for f in fens for k, t, r in _found(chess.Board(f)) if r]
    random.Random(SEED).shuffle(items)
    out: list[dict[str, Any]] = []
    for fen, kind, text in items:
        board = chess.Board(fen)
        found = finding_route(board, kind, text)
        pair = found and boards(board, found["mover"], found["moves"])
        if found and pair:
            out.append(found | {"fen": fen, "start": pair[0].fen(), "end": pair[1].fen()})
        if len(out) == size:
            break
    return out


def evaluate(items: list[dict[str, Any]], js: Path, workers: int = WORKERS) -> None:
    """Add the engine drop (start minus end, the mover's view) and its verdict to each item."""

    def value(engine: chess.engine.SimpleEngine, fen: str) -> float | None:
        best = search(engine, chess.Board(fen))
        return -best[0][1] if best else None  # The opponent is to move: flip to the mover.

    def work(chunk: list[dict[str, Any]]) -> None:
        engine = open_engine(js=js)
        try:
            for item in chunk:
                a, b = value(engine, item["start"]), value(engine, item["end"])
                item["drop"] = None if a is None or b is None else a - b
                item["engine_safe"] = item["drop"] is not None and item["drop"] < DROP_CP
        finally:
            engine.quit()

    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(work, [items[i::workers] for i in range(workers)]))


def main(argv: Sequence[str] | None = None) -> int:
    """Run the four gates and write the report. Returns the exit code."""
    p = argparse.ArgumentParser(prog="premove_ml.safe_reach_check")
    p.add_argument("--pairs", type=Path, default=DATA_DIR / "contrast-pairs-v1")
    p.add_argument("--labels", type=Path, default=DATA_DIR / "sts" / "label-audit-v1")
    p.add_argument("--dump", type=Path, default=DATA_DIR / "dumps" / "positions-v2")
    p.add_argument("--engine", type=Path, default=ENGINE_JS)
    p.add_argument("--out", type=Path, default=OUT_DIR)
    args = p.parse_args(argv)
    pairs = regrade(args.pairs)
    clear = [x for x in pairs if x["shrish"] in ("1", "2") and x["claude"] == "clear"]
    kept = sum(not x["regraded"] for x in clear)
    items = sample(args.dump, SHEET_MONTH, ROWS)
    evaluate(items, args.engine)
    word = {True: "safe", False: "unsafe"}
    table = Counter(f"see {x['unsafe_at']}, engine {word[x['engine_safe']]}" for x in items)
    agree = sum(x["see_safe"] == x["engine_safe"] for x in items) / len(items)
    report = {
        "pairs": {
            "regraded": [x["id"] for x in pairs if x["regraded"]],
            "pair_27": next(x["regraded"] for x in pairs if x["id"] == 27),
            "unclear_regraded": sum(x["regraded"] for x in pairs if x["shrish"] == "unclear"),
            "both_clear_kept": f"{kept} of {len(clear)}",
            "gate_keep": kept >= GATE_KEEP * len(clear),
        },
        "calibration": {"findings": len(items), "agreement": round(agree, 3), "table": table},
        "labels": label_drops(args.labels),
        "sts3": sts3(),
    }
    report["calibration"]["gate"] = agree >= GATE_AGREE
    for x in items:
        x["moves"] = " ".join(m.uci() for m in x["moves"])
    args.out.mkdir(parents=True, exist_ok=True)
    for name, data in (("report", report), ("calibration", items), ("pairs", pairs)):
        text = json.dumps(data, indent=1) + "\n"
        (args.out / f"{name}.json").write_text(text, "utf-8", newline="\n")
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
