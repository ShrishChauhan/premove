"""Board proofs for the coach bake-off (research c13): the fixed set and the remove-a-piece demo.

The demo takes one piece off the board. When the played move loses a lot on the real board and
almost nothing without that piece, the piece is part of why the move fails. The coach can show
that without a sentence that could be wrong. See `plans/c13a-coach-demos.md`.

Usage:
    uv run --package premove-ml python -m premove_ml.coach_demos --rows <concept-rows-v1/rows.parquet>
"""

import argparse
import hashlib
import json
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import chess
import chess.engine
import duckdb

from premove_ml.paths import DATA_DIR
from premove_ml.think_lines import ENGINE_JS, open_engine

PER_GROUP = 50
MIN_GAP = 10.0
"""Win-chance points the played move must lose."""
NODES = 100_000
CAP = 1_000
LOSES, FINE = 150, 50
"""Centipawns: the move fails at `LOSES` or more, and is fine at `FINE` or less."""
ALIVE = 700
"""A probe past this eval is decided, so every move looks fine in it."""
LINE = 5
"""Plies of the reply line in which the mover's own piece must fall."""
MOST = 2
"""More pieces than this that excuse the move explain nothing."""
PROBED = (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)


@dataclass(frozen=True)
class Probe:
    """The board without the piece on `square`: the mover's best eval and the move's loss."""

    square: str
    best: int
    loss: int


def ordered(rows: Path) -> list[dict[str, Any]]:
    """Every held-out mistake, one per game, in sha256 order."""
    source = "'" + rows.as_posix().replace("'", "''") + "'"
    found = duckdb.connect().execute(
        f"SELECT game_id, ply, fen_before AS fen, played, best, quiet, gap FROM {source}"
        " WHERE split = 'test' AND gap >= $gap AND played <> best",
        {"gap": MIN_GAP},
    )
    names = [d[0] for d in found.description or ()]
    table = [dict(zip(names, r, strict=True)) for r in found.fetchall()]
    table.sort(key=lambda r: hashlib.sha256(f"c13/{r['game_id']}:{r['ply']}".encode()).hexdigest())
    first: dict[str, dict[str, Any]] = {}
    for row in table:
        first.setdefault(row["game_id"], row)
    return list(first.values())


def pick_set(table: Sequence[dict[str, Any]], per_group: int = PER_GROUP) -> list[dict[str, Any]]:
    """The first quiet mistakes, then the first other mistakes."""
    return [r for q in (True, False) for r in [x for x in table if x["quiet"] == q][:per_group]]


def fresh(table: Sequence[dict[str, Any]], used: set[str]) -> list[dict[str, Any]]:
    """Rows from unused games, quiet and other in turn."""
    left = [r for r in table if r["game_id"] not in used]
    groups = ([r for r in left if r["quiet"]], [r for r in left if not r["quiet"]])
    return [r for pair in zip(*groups, strict=False) for r in pair]


def without(board: chess.Board, square: chess.Square, played: chess.Move) -> chess.Board | None:
    """The board without one piece. None when it is illegal or `played` is no longer legal."""
    out = board.copy(stack=False)
    out.remove_piece_at(square)
    out.castling_rights = out.clean_castling_rights()
    if not out.has_legal_en_passant():
        out.ep_square = None
    return out if out.is_valid() and played in out.legal_moves else None


def probe_squares(board: chess.Board, played: chess.Move) -> list[chess.Square]:
    """Squares to probe: no pawn, no king, not the moved piece, not a captured one."""
    skip = (played.from_square, played.to_square)
    return [s for s, p in board.piece_map().items() if p.piece_type in PROBED and s not in skip]


def key_piece(
    loss: int, probes: Sequence[Probe], part: Callable[[str], bool]
) -> tuple[str | None, list[str]]:
    """The piece to show, if any, and every piece whose absence excuses the move.

    `part` tells if the piece on a square is part of the refutation. Others are never shown.
    """
    if loss < LOSES:
        return None, []
    excuses = [p for p in probes if p.loss <= FINE and abs(p.best) <= ALIVE]
    squares = sorted(p.square for p in excuses)
    if not 1 <= len(excuses) <= MOST:
        return None, squares
    shown = min(
        (p for p in excuses if part(p.square)), key=lambda p: (p.loss, p.square), default=None
    )
    return shown.square if shown else None, squares


def takes_part(
    board: chess.Board, played: chess.Move, reply: Sequence[str], square: chess.Square
) -> bool:
    """The piece on `square` is part of the refutation.

    The mover's own piece must fall in the first `LINE` plies of the reply line. An enemy piece
    must make the first reply move, or guard the square where it lands.
    """
    piece = board.piece_at(square)
    if piece is None or not reply:
        return False
    after = board.copy(stack=False)
    after.push(played)
    moves = [chess.Move.from_uci(m) for m in reply[:LINE]]
    if piece.color != board.turn:
        first = moves[0]
        if first.from_square == square:
            return True
        after.push(first)
        return square in after.attackers(piece.color, first.to_square)
    at = square
    for move in moves:
        taken = move.to_square
        if after.is_en_passant(move):
            taken = chess.square(chess.square_file(taken), chess.square_rank(move.from_square))
        if move.from_square == at:
            at = move.to_square
        elif taken == at:
            return True
        after.push(move)
    return False


def _clip(score: chess.engine.PovScore, color: chess.Color) -> int:
    return max(-CAP, min(CAP, score.pov(color).score(mate_score=CAP * 10)))


def evals(engine: Any, board: chess.Board, played: chess.Move) -> tuple[int, int, list[str]]:
    """The mover's best eval, its loss with `played`, and the reply line in UCI."""
    limit = chess.engine.Limit(nodes=NODES)
    best = _clip(engine.analyse(board, limit, game=object())["score"], board.turn)
    after = board.copy(stack=False)
    after.push(played)
    if outcome := after.outcome():
        value = 0 if outcome.winner is None else CAP
        return max(best, value), max(0, best - value), []
    info = engine.analyse(after, limit, game=object())
    value = _clip(info["score"], board.turn)
    # The move itself is one of the options, so the best eval is never below it.
    return max(best, value), max(0, best - value), [m.uci() for m in info.get("pv", [])]


def demo(engine: Any, row: Mapping[str, Any]) -> dict[str, Any]:
    """The remove-a-piece result for one row of the set."""
    board, played = chess.Board(row["fen"]), chess.Move.from_uci(row["played"])
    best, loss, reply = evals(engine, board, played)
    probes = []
    if loss >= LOSES:
        for square in sorted(probe_squares(board, played)):
            probe = without(board, square, played)
            if probe is not None:
                b, n, _ = evals(engine, probe, played)
                probes.append(Probe(chess.square_name(square), b, n))
    piece, excuses = key_piece(
        loss, probes, lambda s: takes_part(board, played, reply, chess.parse_square(s))
    )
    return dict(row) | {
        "best_cp": best,
        "loss_cp": loss,
        "reply": reply[:6],
        "key_piece": piece,
        "excuses": excuses,
        "probes": [asdict(p) for p in probes],
    }


def summarize(rows: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, int]]:
    """Rows, rows that lose `LOSES` or more, and rows with a piece to show, per group."""
    out = {}
    for name, quiet in (("quiet", True), ("other", False)):
        part = [r for r in rows if bool(r["quiet"]) == quiet]
        out[name] = {
            "rows": len(part),
            "loses": sum(r["loss_cp"] >= LOSES for r in part),
            "shown": sum(r["key_piece"] is not None for r in part),
            "too_many": sum(len(r["excuses"]) > MOST for r in part),
        }
    return out


def _write_lines(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), "utf-8", newline="\n")


def main(argv: Sequence[str] | None = None) -> int:
    """Fix the set, run the demo on it and print counts and the set's sha256."""
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--rows", type=Path, required=True, help="rows.parquet of concept_rows")
    p.add_argument("--engine", type=Path, default=ENGINE_JS, help="stockfish-19-lite-single.js")
    p.add_argument("--out", type=Path, default=DATA_DIR / "coach-bakeoff-v1")
    p.add_argument("--fresh", type=int, help="run on rows outside the set until N show a piece")
    args = p.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    path, table = args.out / "set.jsonl", ordered(args.rows)
    if not path.exists():
        _write_lines(path, pick_set(table))
    chosen = [json.loads(line) for line in path.read_text("utf-8").splitlines()]
    name = "remove-a-piece"
    if args.fresh is not None:
        chosen, name = fresh(table, {r["game_id"] for r in chosen}), "remove-a-piece-fresh"
    engine, rows = open_engine(js=args.engine), []
    try:
        for row in chosen:
            rows.append(demo(engine, row))
            if args.fresh is not None and sum(bool(r["key_piece"]) for r in rows) >= args.fresh:
                break
    finally:
        engine.quit()
    _write_lines(args.out / f"{name}.jsonl", rows)
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    print(json.dumps({"set_sha256": sha} | summarize(rows), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
