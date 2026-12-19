"""Engine evidence for every tagged study move, computed once and read by every detector (c16).

One row per move. All scores are centipawns from the side of the player who moved, with a mate as
about 100,000.

- `good`: the best lines before the move.
- `played`: the score and the reply line after the move.
- `free`: the opponent's best lines if the player passes. Empty when the player is in check.
- `stops`: each free move of the opponent, then the score after it when the player first plays the
  move, or another good move. None when the free move is no longer legal. A threat that only the
  played move stops says more than one that every good move stops.

The output is local data. Run it in short parts. A rerun goes on where the last one stopped.

Usage:
    uv run --package premove-ml python -m premove_ml.evidence_bank --part 0 --parts 2 --limit 1500
"""

import argparse
import hashlib
import json
import logging
import sys
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

import chess
import chess.engine

ROWS = Path("ml/data/study-reasons-v2/rows.jsonl")
DEPTH = 12
GOOD_LINES = 5
FREE_LINES = 3
OTHERS = 3
"""How many other good moves the `stops` test compares with."""
GOOD_MARGIN = 100
"""A move is good when it is within this many centipawns of the best one."""
LINE_PLIES = 10
MATE = 100_000


def _score(info: Mapping[str, Any], color: chess.Color) -> int:
    score: chess.engine.PovScore = info["score"]
    return score.pov(color).score(mate_score=MATE)


def _lines(
    engine: chess.engine.SimpleEngine, board: chess.Board, color: chess.Color, count: int
) -> list[dict[str, Any]]:
    """The best lines of the side to move, scored for `color`."""
    found = engine.analyse(board, chess.engine.Limit(depth=DEPTH), multipv=count, game=object())
    return [
        {"score": _score(i, color), "line": [m.uci() for m in i["pv"][:LINE_PLIES]]}
        for i in found
        if i.get("pv")
    ]


def _value(engine: chess.engine.SimpleEngine, board: chess.Board, color: chess.Color) -> int:
    """The score of a position for `color`. A finished game needs no engine."""
    if board.is_checkmate():
        return -MATE if board.turn == color else MATE
    if board.is_game_over():
        return 0
    info = engine.analyse(board, chess.engine.Limit(depth=DEPTH), game=object())
    return _score(info, color)


def _after(board: chess.Board, move: chess.Move) -> chess.Board:
    nxt = board.copy(stack=False)
    nxt.push(move)
    return nxt


def evidence(
    engine: chess.engine.SimpleEngine, board: chess.Board, move: chess.Move
) -> dict[str, Any]:
    """The evidence row of one move."""
    me = board.turn
    good = _lines(engine, board, me, GOOD_LINES)
    after = _after(board, move)
    reply = [] if after.is_game_over() else _lines(engine, after, me, 1)
    played = reply[0] if reply else {"score": _value(engine, after, me), "line": []}
    row: dict[str, Any] = {
        "depth": DEPTH,
        "good": good,
        "played": played,
        "free": [],
        "stops": {},
    }
    if board.is_check():
        return row
    passed = _after(board, chess.Move.null())
    if not passed.is_valid() or passed.is_game_over():
        return row
    row["free"] = _lines(engine, passed, me, FREE_LINES)
    near = [g["line"][0] for g in good if g["score"] >= good[0]["score"] - GOOD_MARGIN]
    others = [u for u in near if u != move.uci()][:OTHERS]
    for line in row["free"]:
        free = chess.Move.from_uci(line["line"][0])
        row["stops"][free.uci()] = {}
        for uci in [move.uci(), *others]:
            first = _after(board, chess.Move.from_uci(uci))
            legal = free in first.legal_moves
            row["stops"][free.uci()][uci] = (
                _value(engine, _after(first, free), me) if legal else None
            )
    return row


def load_bank(folder: Path) -> dict[tuple[str, str], dict[str, Any]]:
    """Every evidence row in the folder, by position and move."""
    bank = {}
    for path in sorted(folder.glob("*.jsonl")):
        with path.open(encoding="utf-8") as f:
            for row in map(json.loads, f):
                bank[row["key"][0], row["key"][1]] = row
    return bank


def pending(
    rows: Iterable[Mapping[str, Any]], done: Iterable[tuple[str, str]], part: int, parts: int
) -> list[tuple[str, str]]:
    """The moves of one part that have no evidence yet, in a fixed shuffled order."""

    def order(key: tuple[str, str]) -> int:
        return int(hashlib.md5(" ".join(key).encode()).hexdigest(), 16)

    seen = set(done)
    keys = {(r["fen"], r["move"]) for r in rows}
    return sorted((k for k in keys if order(k) % parts == part and k not in seen), key=order)


def _legal(fen: str, uci: str) -> tuple[chess.Board, chess.Move] | None:
    board, move = chess.Board(fen), chess.Move.from_uci(uci)
    return (board, move) if board.is_valid() and move in board.legal_moves else None


def main(argv: Sequence[str] | None = None) -> int:
    """Compute the next `--limit` rows of one part."""
    from premove_ml.think_lines import open_engine

    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--rows", type=Path, default=ROWS)
    parser.add_argument("--part", type=int, default=0)
    parser.add_argument("--parts", type=int, default=2)
    parser.add_argument("--limit", type=int, default=1500)
    args = parser.parse_args(argv)
    if not args.rows.exists():
        print(f"error: {args.rows} not found. It is local data, not in the repo.", file=sys.stderr)
        return 1
    folder = args.rows.with_name("evidence")
    folder.mkdir(exist_ok=True)
    with args.rows.open(encoding="utf-8") as f:
        todo = pending(map(json.loads, f), load_bank(folder), args.part, args.parts)
    # Each free move search logs a line about the null move. It is expected here.
    logging.getLogger("chess.engine").setLevel(logging.ERROR)
    engine, failed = open_engine(), 0
    try:
        with (folder / f"part-{args.part}.jsonl").open("a", encoding="utf-8", newline="\n") as out:
            for i, (fen, uci) in enumerate(todo[: args.limit]):
                found = _legal(fen, uci)
                if found is None:
                    continue
                try:
                    row = evidence(engine, *found)
                except chess.engine.EngineError:
                    failed += 1
                    if failed > 20:
                        raise
                    engine = open_engine()
                    continue
                # The row's own FEN is the key. `board.fen()` can drop an en passant square.
                out.write(json.dumps({"key": [fen, uci], **row}) + "\n")
                if i % 100 == 0:
                    out.flush()
                    print(f"{i} of {min(args.limit, len(todo))}, {len(todo)} left", flush=True)
    finally:
        engine.close()
    print(f"finished, {failed} failed", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
