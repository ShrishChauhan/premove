r"""The D2a audit: 50 game receipts from dump games, labeled on the board, sampled for Shrish.

Plan: `plans/d2a-receipt-audit.md`. Run from the repo root:

    uv run --package premove-ml python -m premove_ml.receipt_audit --build
    uv run --package premove-ml python -m premove_ml.receipt_audit --sample-audit --score

D2c reran it on seed 2 into `receipt-audit-v2`, with `--exclude` naming the D2a labels.
D2d reran it on seed 3 into `receipt-audit-v3`, with one `--exclude` per earlier round.

`--build` grades dump moves from their Lichess evals with `premove_chess.error_class`. Then
`premove.focus.receipt.build_receipt` runs on one side of one game, the code behind
`GET /focus/receipt`. It keeps 25 Held and 25 Not yet receipts, one per game and per player,
in `labels.csv`. Claude fills `verdict`, `meaning` (the failure kind) and `confidence`.
`--sample-audit` writes an `audit_ui` folder of 10. `--score` counts wrong receipts.
"""

import argparse
import hashlib
import json
import sys
import uuid
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

import chess
import duckdb

from premove.focus.receipt import ReceiptMove, build_receipt
from premove.focus.templates import receipt_text
from premove_chess import ErrorClass, error_class
from premove_ml.audit_ui import HIDDEN
from premove_ml.blunder_labels import _eval
from premove_ml.label_rounds import LABEL_FIELDS as BASE_FIELDS
from premove_ml.label_rounds import _write_json, sample
from premove_ml.paths import DATA_DIR
from premove_ml.sts_agreement import _analysis, _read_csv, _write_csv

OUT_DIR = DATA_DIR / "receipt-audit-v1"
SHARD = DATA_DIR / "dumps" / "positions-v2" / "2026-11" / "shard-0000.parquet"
PER_KIND, GATE_WRONG, AUDIT_SIZE = 25, 2, 10
LABEL_FIELDS = [*BASE_FIELDS, "move", "analysis_url_b", "game_id", "ply", "mover_id", "error"]
CLAIM_FIELDS = ["audit_id", "kind", "move", "analysis_url", "analysis_url_b", "sentence"]
CLAIM_FIELDS += ["claim", "your_verdict"]
AUDIT_LABELS = {
    "claim_title": "Check one game receipt",
    "sentence": "Position",
    "claim": "Receipt",
    "ask_claim": "Is every fact in this receipt true on the board? First board: before the"
    " move, with the move arrow. Second board: after it.",
}
_COLUMNS = (
    "game_id, ply, speed, fen_before, uci, mover, mover_id, eval_before_cp, eval_before_mate,"
    " eval_after_cp, eval_after_mate, CAST(played_at AS VARCHAR) AS played_at"
)


def grade(
    fen: str, uci: str, b_cp: int | None, b_mate: int | None, a_cp: int | None, a_mate: int | None
) -> ErrorClass | None:
    """The product grade of one dump move. None without an eval before or after."""
    before, after = _eval(b_cp, b_mate), _eval(a_cp, a_mate)
    if before is None or after is None:
        return None
    return error_class(fen, before, after)


def receipts(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, str]]:
    """The receipt of each side of each game, in row order. Rows are dump rows in ply order."""
    sides: dict[tuple[str, str], list[ReceiptMove]] = {}
    players: dict[tuple[str, str], str] = {}
    for r in rows:
        error = grade(
            r["fen_before"],
            r["uci"],
            r["eval_before_cp"],
            r["eval_before_mate"],
            r["eval_after_cp"],
            r["eval_after_mate"],
        )
        if error is None:
            continue
        key = (str(r["game_id"]), str(r["mover"]))
        players[key] = str(r["mover_id"])
        sides.setdefault(key, []).append(
            ReceiptMove(
                game_id=uuid.uuid5(uuid.NAMESPACE_URL, key[0]),
                played_at=datetime.fromisoformat(str(r["played_at"])),
                speed=str(r["speed"]),
                ply=int(r["ply"]),
                epd=str(r["fen_before"]),
                move_uci=str(r["uci"]),
                error=error,
            )
        )
    out = []
    for key, moves in sides.items():
        found = build_receipt(moves)
        if found is None:
            continue
        shown = found.shown
        held = shown.outcome == "held"
        board = chess.Board(shown.move.epd)
        out.append(
            {f: "" for f in LABEL_FIELDS}
            | {
                "id": f"{key[0]}-{shown.move.ply}",
                "kind": "held" if held else "not yet",
                "move": shown.san,
                "analysis_url": _analysis(board.fen()),
                "analysis_url_b": _analysis(shown.fen_after),
                "sentence": f"{shown.color.capitalize()} played {shown.san}."
                f" Engine grade: {shown.move.error}.",
                "claim": f"{'Held' if held else 'Not yet'}. {receipt_text(shown)}",
                "game_id": key[0],
                "ply": str(shown.move.ply),
                "mover_id": players[key],
                "error": shown.move.error,
            }
        )
    return out


def _order(row: Mapping[str, str], seed: int) -> str:
    return hashlib.sha256(f"{seed}:{row['id']}".encode()).hexdigest()


def pick(
    found: Sequence[dict[str, str]], per_kind: int, seed: int, skip: frozenset[str] = frozenset()
) -> list[dict[str, str]]:
    """Up to `per_kind` receipts per kind, one per game and one per player, in seeded order.

    Games in `skip`, such as those of an earlier round, are left out.
    """
    games: set[str] = set(skip)
    players: set[str] = set()
    counts: Counter[str] = Counter()
    out = []
    for r in sorted(found, key=lambda r: _order(r, seed)):
        if r["game_id"] in games or r["mover_id"] in players or counts[r["kind"]] >= per_kind:
            continue
        games.add(r["game_id"])
        players.add(r["mover_id"])
        counts[r["kind"]] += 1
        out.append(r)
    return sorted(out, key=lambda r: (r["kind"], r["id"]))


def played_games(paths: Sequence[Path]) -> frozenset[str]:
    """The games of earlier rounds: every `game_id` in each labels file."""
    return frozenset(r["game_id"] for path in paths for r in _read_csv(path))


def load_rows(shard: Path, games: int, seed: int) -> list[dict[str, Any]]:
    """Every row of `games` seeded games of one dump shard, in game and ply order."""
    con = duckdb.connect()
    for setting in ("enable_progress_bar = false", "memory_limit = '512MB'", "threads = 2"):
        con.execute(f"SET {setting}")
    src = f"read_parquet('{shard.as_posix()}')"
    query = f"""
        WITH g AS (SELECT DISTINCT game_id FROM {src}
                   ORDER BY hash(game_id || $seed) LIMIT $games)
        SELECT {_COLUMNS} FROM {src} JOIN g USING (game_id) ORDER BY game_id, ply"""
    cur = con.execute(query, {"seed": str(seed), "games": games})
    names = [d[0] for d in cur.description]
    return [dict(zip(names, row, strict=True)) for row in cur.fetchall()]


def write_audit(labels: Sequence[Mapping[str, str]], folder: Path, seed: int, size: int) -> int:
    """An `audit_ui` folder of `size` labels, half per kind, labels hidden.

    The `label_rounds` sampler draws each half.
    """
    if any(not r["verdict"] for r in labels):
        raise ValueError("Every receipt needs a verdict before the sample.")
    folder.mkdir(parents=True, exist_ok=True)
    kinds = sorted({r["kind"] for r in labels})
    half = [[r for r in labels if r["kind"] == k] for k in kinds]
    picked = [r for mine in half for r in sample(mine, seed, size=size // len(kinds))]
    rows = [
        {f: r.get(f, "") for f in CLAIM_FIELDS} | {"audit_id": r["id"], "your_verdict": ""}
        for r in picked
    ]
    _write_csv(folder / "audit-claims.csv", CLAIM_FIELDS, rows)
    _write_csv(folder / "audit-completeness.csv", ["answer_id", "move", "analysis_url"], [])
    hidden = {
        f"claim-{r['id']}": f"Claude: {r['verdict']}"
        + (f", {r['meaning']}" if r["meaning"] else "")
        for r in picked
    }
    _write_json(folder / HIDDEN, hidden)
    _write_json(folder / "audit-labels.json", AUDIT_LABELS)
    return len(rows)


def summary(labels: Sequence[Mapping[str, str]]) -> dict[str, Any]:
    """Wrong receipts against the gate, by receipt kind and by failure kind."""
    wrong = [r for r in labels if r["verdict"] == "incorrect"]
    return {
        "receipts": len(labels),
        "wrong": len(wrong),
        "gate_pass": len(wrong) <= GATE_WRONG,
        "wrong_by_kind": dict(Counter(r["kind"] for r in wrong)),
        "failures": dict(Counter(r["meaning"] for r in wrong)),
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Build the receipts, write the audit sample or score the labels. Returns the exit code."""
    p = argparse.ArgumentParser(prog="premove_ml.receipt_audit", description=__doc__.split("\n")[0])
    p.add_argument("--build", action="store_true", help="Build 50 receipts into labels.csv.")
    p.add_argument("--sample-audit", action="store_true", help="Write the audit_ui folder.")
    p.add_argument("--score", action="store_true", help="Count wrong receipts.")
    p.add_argument("--shard", type=Path, default=SHARD)
    p.add_argument("--games", type=int, default=1500, help="Games to read from the shard.")
    p.add_argument("--out", type=Path, default=OUT_DIR)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument(
        "--exclude", type=Path, action="append", default=[], help="A labels.csv to leave out."
    )
    args = p.parse_args(argv)
    labels_csv = args.out / "labels.csv"
    if args.build:
        args.out.mkdir(parents=True, exist_ok=True)
        found = receipts(load_rows(args.shard, args.games, args.seed))
        picked = pick(found, PER_KIND, args.seed, played_games(args.exclude))
        _write_csv(labels_csv, LABEL_FIELDS, picked)
        kinds = Counter(r["kind"] for r in picked)
        print(f"{len(found)} receipts in {args.games} games. Kept {dict(kinds)}: {labels_csv}")
    if args.sample_audit:
        n = write_audit(_read_csv(labels_csv), args.out / "audit", args.seed, AUDIT_SIZE)
        print(f"{n} items. Open them with premove_ml.audit_ui --dir {args.out / 'audit'}")
    if args.score:
        result = summary(_read_csv(labels_csv))
        _write_json(args.out / "summary.json", result)
        print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
