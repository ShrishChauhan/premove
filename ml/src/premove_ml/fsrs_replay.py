"""FSRS replay on implicit attempts (H1b): does a memory model predict repeats?

A repeat is a later attempt by the same player on the same theme. It counts as a review of
the earlier one: found is a pass (Good), missed is a lapse (Again). The first attempt of each
player and theme starts the memory and is not scored.

FSRS-6 is the shared rule in `premove_chess.fsrs`, written by hand from the
open-spaced-repetition wiki with its default weights.

Two baselines stand for fixed intervals: one found rate per elapsed-days bucket, and one
overall rate. Both fit on October reviews. All models score November reviews.

Usage:
    uv run --package premove-ml python -m premove_ml.fsrs_replay
"""

import argparse
import itertools
import json
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from premove_chess.fsrs import AGAIN, DEFAULT_WEIGHTS, GOOD, first_state, retrievability, review
from premove_ml.blunder_risk import auc, log_loss
from premove_ml.learner_models import (
    FORGET_EDGES,
    FORGET_LABELS,
    MONTHS,
    OUT_DIR,
    Attempts,
    calibration_error,
    load,
)
from premove_ml.paths import DATA_DIR

VERSION = "v1"
SCALE_GRID = (0.01, 0.03, 0.1, 0.3, 1.0, 3.0)
DECAY_GRID = (0.02, 0.05, 0.1542, 0.5)


def with_fit(scale: float, decay: float) -> tuple[float, ...]:
    """Default weights with the initial stabilities w0 to w3 scaled and decay w20 set."""
    w = list(DEFAULT_WEIGHTS)
    w[:4] = [scale * x for x in w[:4]]
    w[20] = decay
    return tuple(w)


@dataclass(frozen=True)
class Replay:
    """Per attempt: is it a repeat, days since the last attempt, and FSRS recall before it."""

    is_review: np.ndarray
    elapsed: np.ndarray
    recall: np.ndarray


def replay(a: Attempts, w: Sequence[float] = DEFAULT_WEIGHTS) -> Replay:
    """Run FSRS over the attempts in time order, one memory per player and theme."""
    memory: dict[tuple[int, int], tuple[float, float, float]] = {}
    n = len(a.found)
    is_review = np.zeros(n, bool)
    elapsed = np.full(n, np.nan)
    recall = np.full(n, np.nan)
    for i, (p, th, day, y) in enumerate(zip(a.player, a.theme, a.days, a.found, strict=True)):
        key, grade, day = (int(p), int(th)), GOOD if y else AGAIN, float(day)
        if key not in memory:
            memory[key] = (*first_state(grade, w), day)
            continue
        s, d, last = memory[key]
        t = day - last
        is_review[i], elapsed[i], recall[i] = True, t, retrievability(t, s, w)
        memory[key] = (*review(s, d, t, grade, w), day)
    return Replay(is_review, elapsed, recall)


def interval_rates(elapsed: np.ndarray, found: np.ndarray, fit: np.ndarray) -> np.ndarray:
    """Found rate per elapsed-days bucket, fit on `fit` rows. Empty buckets get the fit rate."""
    bucket = np.searchsorted(FORGET_EDGES, elapsed, "right")
    overall = float(found[fit].mean())
    rates = [
        float(found[fit & (bucket == b)].mean()) if (fit & (bucket == b)).any() else overall
        for b in range(len(FORGET_LABELS))
    ]
    return np.asarray(rates)[bucket]


def _metrics(y: np.ndarray, p: np.ndarray) -> dict[str, float]:
    return {
        "auc": round(auc(y, p), 4),
        "log_loss": round(log_loss(y, p), 4),
        "calibration_error": round(calibration_error(y, p), 2),
        "mean_prediction": round(100 * float(p.mean()), 2),
    }


def _fit(a: Attempts, fit: np.ndarray) -> tuple[float, float, Replay]:
    """The initial stability scale and decay with the lowest October log loss."""
    best: tuple[float, float, float, Replay] | None = None
    for scale, decay in itertools.product(SCALE_GRID, DECAY_GRID):
        r = replay(a, with_fit(scale, decay))
        loss = log_loss(a.found[fit & r.is_review], r.recall[fit & r.is_review])
        if best is None or loss < best[0]:
            best = (loss, scale, decay, r)
    assert best is not None
    return best[1], best[2], best[3]


def run(a: Attempts) -> dict[str, Any]:
    """Replay, fit and score. Returns the report body."""
    default = replay(a)
    fit, test = ~a.test & default.is_review, a.test & default.is_review
    scale, decay, fitted = _fit(a, fit)
    y = a.found
    preds = {
        "fsrs_default": default.recall,
        "fsrs_fit": fitted.recall,
        "interval_rate": interval_rates(default.elapsed, y, fit),
        "overall_rate": np.full(len(y), float(y[fit].mean())),
    }
    rev = default.is_review
    return {
        "attempts": len(y),
        "reviews": int(rev.sum()),
        "test_reviews": int(test.sum()),
        "test_found_rate": round(100 * float(y[test].mean()), 2),
        "test_median_days": round(float(np.median(default.elapsed[test])), 2),
        "test_same_day_share": round(float(np.mean(default.elapsed[test] < 1)), 3),
        "fit": {"scale": scale, "decay": decay},
        "models": {m: _metrics(y[test], p[test]) for m, p in preds.items()},
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Run H1b and write the report. Returns the exit code."""
    from premove_ml.tracking import git_commit, start_run

    p = argparse.ArgumentParser(prog="premove_ml.fsrs_replay", description=__doc__.split("\n")[0])
    p.add_argument("--attempts-dir", type=Path, default=DATA_DIR / "attempts" / "attempts-v1")
    args = p.parse_args(argv)
    start = time.monotonic()
    a, _ = load(args.attempts_dir)
    report = {"version": VERSION, "months": list(MONTHS), **run(a), "commit": git_commit()}
    report["seconds"] = round(time.monotonic() - start, 1)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"fsrs-replay-{VERSION}.json"
    path.write_text(json.dumps(report, indent=2) + "\n", "utf-8", newline="\n")
    with start_run("fsrs-replay"):
        import mlflow

        mlflow.log_params({"version": VERSION, "commit": report["commit"], **report["fit"]})
        mlflow.log_metrics(
            {f"{m}_{k}": v for m, row in report["models"].items() for k, v in row.items()}
        )
        mlflow.log_artifact(str(path))
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
