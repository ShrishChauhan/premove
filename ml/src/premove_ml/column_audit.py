r"""The D25 column audit: 30 Monday columns from dump games, ready for a claim audit.

Plan: `plans/d25-monday-column.md`. Run from the repo root:

    uv run --package premove-ml python -m premove_ml.column_audit

Moves are graded like the D2 receipt audit. Each player's moves in the 7 days up to their
newest game in the sample form one week. Dump games are rated. `build_column` runs on that
week, the code behind `GET /focus/column`. With no held moment in the week, the newest
held moment before it fills a quiet column. `columns.csv` keeps 30 columns, one per
player, in seeded order. Each row lists every moment of the week, so the counts can be
checked. The auditor fills `verdict` and `notes`.
"""

import argparse
import hashlib
import sys
import uuid
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import chess

from premove.focus.column import build_column
from premove.focus.receipt import ReceiptMove, moment
from premove_ml.paths import DATA_DIR
from premove_ml.receipt_audit import SHARD, grade, load_rows
from premove_ml.sts_agreement import _analysis, _write_csv

OUT_DIR = DATA_DIR / "column-audit-v1"
COLUMNS = 30
WEEK = timedelta(days=7)
FIELDS = ["id", "kind", "move", "analysis_url", "analysis_url_b", "title", "paragraph"]
FIELDS += ["watch", "week", "verdict", "notes"]


def player_moves(rows: Sequence[Mapping[str, Any]]) -> dict[str, list[ReceiptMove]]:
    """Each player's graded moves, newest game first, in ply order."""
    out: dict[str, list[ReceiptMove]] = {}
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
        out.setdefault(str(r["mover_id"]), []).append(
            ReceiptMove(
                game_id=uuid.uuid5(uuid.NAMESPACE_URL, str(r["game_id"])),
                played_at=datetime.fromisoformat(str(r["played_at"])),
                speed=str(r["speed"]),
                ply=int(r["ply"]),
                epd=str(r["fen_before"]),
                move_uci=str(r["uci"]),
                error=error,
            )
        )
    for moves in out.values():
        moves.sort(key=lambda m: (-m.played_at.timestamp(), str(m.game_id), m.ply))
    return out


def column_row(player: str, moves: Sequence[ReceiptMove]) -> dict[str, str] | None:
    """The column of the player's week up to their newest game. None without one."""
    start = moves[0].played_at - WEEK
    in_week = [m for m in moves if m.played_at > start]
    week = [found for found in map(moment, in_week) if found is not None]
    older = (moment(m) for m in moves if m.played_at <= start)
    earlier = next((f for f in older if f is not None and f.outcome == "held"), None)
    column = build_column(week, len({m.game_id for m in in_week}), earlier)
    if column is None:
        return None
    shown = column.moment
    listed = [f"{f.outcome} {f.piece} {f.square}, move {f.move_number} {f.san}" for f in week]
    return {f: "" for f in FIELDS} | {
        "id": f"{player}-{shown.move.game_id.hex[:8]}-{shown.move.ply}",
        "kind": column.kind,
        "move": shown.san,
        "analysis_url": _analysis(chess.Board(shown.move.epd).fen()),
        "analysis_url_b": _analysis(shown.fen_after),
        "title": column.title,
        "paragraph": column.paragraph,
        "watch": column.watch,
        "week": "; ".join(listed),
    }


def columns(rows: Sequence[Mapping[str, Any]], size: int, seed: int) -> list[dict[str, str]]:
    """Up to `size` columns, one per player, in seeded order."""
    players = player_moves(rows)
    order = sorted(players, key=lambda p: hashlib.sha256(f"{seed}:{p}".encode()).hexdigest())
    out: list[dict[str, str]] = []
    for player in order:
        if len(out) == size:
            break
        if (row := column_row(player, players[player])) is not None:
            out.append(row)
    return out


def main(argv: Sequence[str] | None = None) -> int:
    """Write `columns.csv`. Returns the exit code."""
    p = argparse.ArgumentParser(prog="premove_ml.column_audit", description=__doc__.split("\n")[0])
    p.add_argument("--shard", type=Path, default=SHARD)
    p.add_argument("--games", type=int, default=1500, help="Games to read from the shard.")
    p.add_argument("--out", type=Path, default=OUT_DIR)
    p.add_argument("--seed", type=int, default=1)
    args = p.parse_args(argv)
    found = columns(load_rows(args.shard, args.games, args.seed), COLUMNS, args.seed)
    args.out.mkdir(parents=True, exist_ok=True)
    _write_csv(args.out / "columns.csv", FIELDS, found)
    kinds = dict(Counter(row["kind"] for row in found))
    print(f"{len(found)} columns {kinds}: {args.out / 'columns.csv'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
