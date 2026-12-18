"""Test whether Maia-2 tells which reason to say first.

A reason narrows the moves to those that carry it out. If hearing it doubles their odds, the
played move gains most from the reason whose moves hold the least Maia-2 probability. The
labels are the main reasons from public study comments (G6f, tags only). The gate asks if this
helps choose the labelled reason beyond the kind of reason alone.

Usage:
    ... -m premove_ml.teaching_value --build                  write the positions for Kaggle
    ... -m premove_ml.teaching_value --positions <file>       read Maia-2 (Kaggle)
    ... -m premove_ml.teaching_value --score <folder>         run the gate on the laptop
"""

import argparse
import hashlib
import json
import sys
import time
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import chess
import numpy as np
import numpy.typing as npt

from premove_ml.human_optimal import open_maia
from premove_ml.paths import DATA_DIR, MLRUNS_DIR
from premove_ml.public_annotations import TAGS, confirms

VERSION = "v1"
POSITIONS_FILE = "teaching-positions.jsonl"
ROWS = DATA_DIR / "public-annotations-v1" / "rows.jsonl"
RATINGS = (1100, 1500, 1900)
GATE_RATING = 1500
GATE_GAIN = 0.03
FOLDS, REPEATS, DRAWS = 5, 3, 2000
KINDS = tuple(TAGS)

type Floats = npt.NDArray[np.float64]
type MaiaFn = Callable[[str, int, int], dict[str, float]]


def carriers(fen: str, tag: str) -> list[str]:
    """The legal moves that carry out a reason, in UCI."""
    board = chess.Board(fen)
    return [m.uci() for m in board.legal_moves if confirms(board, m, tag)]


def candidates(fen: str, uci: str) -> dict[str, list[str]]:
    """Each reason the move carries out, with every move that does."""
    board, move = chess.Board(fen), chess.Move.from_uci(uci)
    return {t: carriers(fen, t) for t in KINDS if confirms(board, move, t)}


def rise(policy: Mapping[str, float], moves: Sequence[str], uci: str, boost: float = 2.0) -> float:
    """The gain in the move's probability when the reason's moves get `boost` times the odds."""
    mass = sum(policy.get(m, 0.0) for m in moves)
    odds = policy.get(uci, 0.0) * (boost if uci in moves else 1.0)
    return odds / (1 + (boost - 1) * mass) - policy.get(uci, 0.0)


@dataclass(frozen=True)
class Choice:
    """One labelled move with two or more reasons. `share` is the probability of each one's moves."""

    study: str
    kinds: tuple[str, ...]
    share: tuple[float, ...]
    label: int


def choices(
    rows: Sequence[Mapping[str, Any]], policy: Callable[[str], Mapping[str, float]]
) -> list[Choice]:
    """The first-tag rows that leave a choice between reasons."""
    out = []
    for row in rows:
        found = candidates(row["fen"], row["move"]) if row["first"] else {}
        if len(found) < 2:
            continue
        odds = policy(row["fen"])
        share = tuple(max(sum(odds.get(m, 0.0) for m in ms), 1e-4) for ms in found.values())
        out.append(Choice(row["study"], tuple(found), share, list(found).index(row["tag"])))
    return out


def _inputs(choice: Choice, use_share: bool) -> Floats:
    x = np.zeros((len(choice.kinds), len(KINDS) + 1))
    for i, (kind, share) in enumerate(zip(choice.kinds, choice.share, strict=True)):
        x[i, KINDS.index(kind)] = 1
        x[i, -1] = -np.log(share) if use_share else 0
    return x


def _fit(train: Sequence[Choice], use_share: bool) -> Floats:
    """A conditional logit over each move's reasons, with a ridge of 1."""
    data = [(_inputs(c, use_share), c.label) for c in train]
    w: Floats = np.zeros(len(KINDS) + 1)
    for _ in range(400):
        grad = w.copy()
        for x, label in data:
            z = x @ w
            p = np.exp(z - z.max())
            grad -= x[label] - (p / p.sum()) @ x
        w -= 2 * grad / len(data)
    return w


def hits(rows: Sequence[Choice], use_share: bool) -> Floats:
    """Per row, how often the top reason is the label. Grouped folds keep a study together."""
    out = np.zeros((REPEATS, len(rows)))
    for r in range(REPEATS):
        fold = [int(hashlib.md5(f"{r}{c.study}".encode()).hexdigest(), 16) % FOLDS for c in rows]
        for f in sorted(set(fold)):
            train = [c for c, g in zip(rows, fold, strict=True) if g != f]
            w = _fit(train or rows, use_share)
            for i, c in enumerate(rows):
                if fold[i] == f:
                    out[r, i] = np.argmax(_inputs(c, use_share) @ w) == c.label
    mean: Floats = out.mean(axis=0)
    return mean


def gain(rows: Sequence[Choice], a: Floats, b: Floats, seed: int = 1) -> dict[str, float]:
    """Mean of `b - a` with a 95% interval that resamples whole studies."""
    groups = defaultdict(list)
    for i, c in enumerate(rows):
        groups[c.study].append(i)
    index = [np.array(v) for v in groups.values()]
    rng = np.random.default_rng(seed)
    diff = b - a
    draws = [
        diff[np.concatenate([index[k] for k in rng.integers(len(index), size=len(index))])].mean()
        for _ in range(DRAWS)
    ]
    low, high = np.percentile(draws, [2.5, 97.5])
    return {"gain": float(diff.mean()), "low": float(low), "high": float(high)}


def score(rows: Sequence[Mapping[str, Any]], policies: Mapping[str, Any]) -> dict[str, Any]:
    """Top-1 and gain over the kind of reason: equal odds, then Maia-2 at each rating."""

    def equal(fen: str) -> dict[str, float]:
        legal = [m.uci() for m in chess.Board(fen).legal_moves]
        return dict.fromkeys(legal, 1 / len(legal))

    sources: dict[str, Callable[[str], Mapping[str, float]]] = {"equal": equal}
    for rating in map(str, RATINGS):
        sources[rating] = {fen: row[rating] for fen, row in policies.items()}.__getitem__
    base = hits(choices(rows, equal), False)
    out: dict[str, Any] = {"n": len(base), "kind_only": float(base.mean())}
    for name, policy in sources.items():
        mine = choices(rows, policy)
        both = hits(mine, True)
        alone = np.mean([np.argmin(c.share) == c.label for c in mine])
        out[name] = {"alone": float(alone), "with_kind": float(both.mean())}
        out[name] |= gain(mine, base, both)
    gate = out[str(GATE_RATING)]
    out["pass"] = bool(gate["gain"] >= GATE_GAIN and gate["low"] > 0)
    return out


def _jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text("utf-8").splitlines()]


def build(rows: Path, out: Path) -> int:
    """Write each labelled position once. No study, tag or move leaves the laptop."""
    fens = sorted({r["fen"] for r in _jsonl(rows) if r["first"]})
    out.mkdir(parents=True, exist_ok=True)
    text = "".join(json.dumps({"fen": f}) + "\n" for f in fens)
    (out / POSITIONS_FILE).write_text(text, "utf-8", newline="\n")
    return len(fens)


def run(
    positions: Path, out_dir: Path, limit: int | None, commit: str, maia: MaiaFn
) -> dict[str, Any]:
    """Read Maia-2's move odds for each position at each rating."""
    started = time.monotonic()
    folder = out_dir / (f"teaching-{VERSION}" + ("" if limit is None else "-sample"))
    folder.mkdir(parents=True, exist_ok=True)
    fens = [r["fen"] for r in _jsonl(positions)][:limit]
    with (folder / "policies.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for fen in fens:
            f.write(json.dumps({"fen": fen} | {str(r): maia(fen, r, r) for r in RATINGS}) + "\n")
    wall = round(time.monotonic() - started, 1)
    manifest = {"version": VERSION, "commit": commit, "positions": len(fens), "wall_s": wall}
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2), "utf-8")
    return manifest


def log_manifest(manifest: Mapping[str, Any], mlruns_dir: Path) -> None:
    """Log one MLflow run in the `teaching-value` experiment from a finished manifest."""
    import mlflow

    from premove_ml.tracking import start_run

    with start_run("teaching-value", mlruns_dir):
        mlflow.log_params({"version": manifest["version"], "commit": manifest["commit"]})
        mlflow.log_metrics({k: manifest[k] for k in ("positions", "wall_s")})


def main(argv: Sequence[str] | None = None) -> int:
    """Build the positions, read Maia-2, or score the gate."""
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--build", action="store_true")
    p.add_argument("--score", type=Path, help="folder with policies.jsonl")
    p.add_argument("--rows", type=Path, default=ROWS)
    p.add_argument("--positions", type=Path, default=DATA_DIR / "teaching" / "inputs-v1")
    p.add_argument("--out-dir", type=Path, default=DATA_DIR / "teaching")
    p.add_argument("--workers", type=int, default=1, help="unused, the Kaggle kernel passes it")
    p.add_argument("--limit", type=int)
    p.add_argument("--commit", default="unknown")
    p.add_argument("--no-mlflow", action="store_true")
    args = p.parse_args(argv)
    if args.build:
        print(f"Wrote {build(args.rows, args.positions)} positions to {args.positions}.")
        return 0
    if args.score:
        policies = {r["fen"]: r for r in _jsonl(args.score / "policies.jsonl")}
        result = score(_jsonl(args.rows), policies)
        (args.score / "score.json").write_text(json.dumps(result, indent=2), "utf-8")
        print(json.dumps(result, indent=2))
        return 0
    source = args.positions / POSITIONS_FILE if args.positions.is_dir() else args.positions
    manifest = run(source, args.out_dir, args.limit, args.commit, open_maia())
    if not args.no_mlflow:
        log_manifest(manifest, MLRUNS_DIR)
    print(json.dumps(manifest))
    return 0


if __name__ == "__main__":
    sys.exit(main())
