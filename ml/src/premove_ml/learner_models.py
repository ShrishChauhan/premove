"""Learner models on implicit attempts (H1a): will this player find this tactic?

Three models predict whether an attempt is found:
- Rating-only: logistic on the player's rating and the theme.
- Single-concept Elo: one skill per player on top of the rating model, updated after each
  attempt by K / (1 + slope * n) times the error, where n counts the player's earlier
  attempts. The shrinking step is the uncertainty rule of Elo for education (Pelanek, 2016).
- Multi-concept Elo: the same skill plus one offset per player and theme.

Elo runs over both months in time order and is scored on November with the prediction made
before each update. October fits the rating model and picks K. Forgetting curves give the
found rate by days since the player's last attempt of the same theme.

Usage:
    uv run --package premove-ml python -m premove_ml.learner_models
"""

import argparse
import itertools
import json
import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from premove_ml.blunder_risk import auc, fit_logistic, log_loss
from premove_ml.paths import DATA_DIR

VERSION = "v1"
MONTHS = ("2026-10", "2026-11")
START = datetime(2026, 10, 1, tzinfo=UTC)
TEST_FROM_DAY = 31.0
"""November starts on day 31 after `START`. Attempts from then on are the test set."""
OUT_DIR = DATA_DIR / "learner"
BAND = (0.60, 0.95)
"""The calibration band: the success range the session planner aims at."""
SLOPE = 0.05
K_GRID = (0.1, 0.2, 0.4, 0.8)
GATE_AUC, GATE_CALIBRATION = 0.72, 5.0
FORGET_EDGES = (1.0, 3.0, 7.0, 14.0)
FORGET_LABELS = ("<1", "1-3", "3-7", "7-14", "14+")
FORGET_THEMES = ("fork", "hangingPiece")


@dataclass(frozen=True)
class Attempts:
    """Attempt rows in time order. `player` and `theme` are indices."""

    player: np.ndarray
    theme: np.ndarray
    elo: np.ndarray
    days: np.ndarray
    found: np.ndarray
    test: np.ndarray


def calibration_error(
    y: np.ndarray, p: np.ndarray, band: tuple[float, float] = BAND, width: float = 0.05
) -> float:
    """Mean gap between predicted and found rate in points, over 5-point bins in the band.

    Each bin weighs by its attempts. NaN when no prediction falls in the band.
    """
    edges = np.arange(band[0], band[1] + 1e-9, width)
    gaps, weights = [], []
    for low, high in itertools.pairwise(edges):
        mask = (p >= low) & (p < high)
        if mask.any():
            gaps.append(abs(float(np.mean(y[mask])) - float(np.mean(p[mask]))))
            weights.append(int(mask.sum()))
    return float(100 * np.average(gaps, weights=weights)) if weights else float("nan")


def _rating_features(a: Attempts) -> np.ndarray:
    themes = int(a.theme.max()) + 1
    dummies = [(a.theme == t).astype(float) for t in range(1, themes)]
    return np.column_stack([(a.elo - 1500) / 400, *dummies])


def rating_logits(a: Attempts, fit: np.ndarray) -> np.ndarray:
    """The rating-only model's logit for every row, fit on the `fit` rows."""
    x = _rating_features(a)
    model = fit_logistic(x[fit], a.found[fit])
    p = np.clip(model.predict(x), 1e-6, 1 - 1e-6)
    return np.asarray(np.log(p / (1 - p)), float)


def elo(a: Attempts, prior: np.ndarray, k: float, k_theme: float | None = None) -> np.ndarray:
    """Elo predictions, each made before that attempt's update.

    Args:
        a: Attempts in time order.
        prior: The rating model's logit per row. Elo learns the player's offset from it.
        k: Step of the player's skill.
        k_theme: Step of the player's offset per theme. None gives single-concept Elo.
    """
    skill = np.zeros(int(a.player.max()) + 1)
    seen = np.zeros_like(skill)
    themes = int(a.theme.max()) + 1
    offset = np.zeros((len(skill), themes))
    seen_theme = np.zeros_like(offset)
    out = np.empty(len(prior))
    for i, (p, t, y) in enumerate(zip(a.player, a.theme, a.found, strict=True)):
        z = prior[i] + skill[p] + offset[p, t]
        q = 1 / (1 + np.exp(-z))
        out[i] = q
        error = float(y) - q
        skill[p] += k / (1 + SLOPE * seen[p]) * error
        seen[p] += 1
        if k_theme is not None:
            offset[p, t] += k_theme / (1 + SLOPE * seen_theme[p, t]) * error
            seen_theme[p, t] += 1
    return out


def forgetting(a: Attempts, names: Mapping[int, str]) -> dict[str, dict[str, Any]]:
    """Found rate by days since the player's previous attempt of the same theme."""
    last: dict[tuple[int, int], float] = {}
    gaps = np.full(len(a.days), np.nan)
    for i, (p, t, d) in enumerate(zip(a.player, a.theme, a.days, strict=True)):
        key = (int(p), int(t))
        if key in last:
            gaps[i] = d - last[key]
        last[key] = float(d)
    labels = np.array(FORGET_LABELS)[np.searchsorted(FORGET_EDGES, np.nan_to_num(gaps), "right")]
    out: dict[str, dict[str, Any]] = {}
    for t, name in names.items():
        out[name] = {}
        for label in FORGET_LABELS:
            mask = (a.theme == t) & ~np.isnan(gaps) & (labels == label)
            if mask.any():
                found = round(100 * float(a.found[mask].mean()), 2)
                out[name][label] = {"attempts": int(mask.sum()), "found": found}
    return out


def _metrics(y: np.ndarray, p: np.ndarray) -> dict[str, float]:
    return {
        "auc": round(auc(y, p), 4),
        "log_loss": round(log_loss(y, p), 4),
        "calibration_error": round(calibration_error(y, p), 2),
        "in_band_share": round(float(np.mean((p >= BAND[0]) & (p < BAND[1]))), 3),
    }


def _tune(a: Attempts, prior: np.ndarray, multi: bool) -> tuple[float, float | None]:
    """The K pair with the lowest October log loss."""
    fit = ~a.test
    best: tuple[float, tuple[float, float | None]] | None = None
    for k in K_GRID:
        for kt in K_GRID if multi else (None,):
            loss = log_loss(a.found[fit], elo(a, prior, k, kt)[fit])
            if best is None or loss < best[0]:
                best = (loss, (k, kt))
    assert best is not None
    return best[1]


def load(attempts_dir: Path) -> tuple[Attempts, dict[int, str]]:
    """Both months in time order, with player and theme indices."""
    import duckdb

    files = [str(attempts_dir / m / "shard-*.parquet") for m in MONTHS]
    relation = duckdb.sql(
        f"""
        select player_id, theme, mover_elo, found,
               (epoch(played_at) - {START.timestamp()}) / 86400 as days
        from read_parquet({files}) order by days, game_id, ply, theme
        """
    )
    assert relation is not None
    rows = {k: np.asarray(v) for k, v in relation.fetchnumpy().items()}
    _, player = np.unique(rows["player_id"], return_inverse=True)
    names, theme = np.unique(rows["theme"], return_inverse=True)
    days = rows["days"].astype(float)
    a = Attempts(
        player, theme, rows["mover_elo"].astype(float), days, rows["found"], days >= TEST_FROM_DAY
    )
    return a, {i: str(n) for i, n in enumerate(names)}


def run(a: Attempts, names: Mapping[int, str]) -> dict[str, Any]:
    """Fit, tune and score the three models. Returns the report body."""
    prior = rating_logits(a, ~a.test)
    k1 = _tune(a, prior, multi=False)
    k2 = _tune(a, prior, multi=True)
    preds = {
        "rating": 1 / (1 + np.exp(-prior)),
        "elo_single": elo(a, prior, *k1),
        "elo_multi": elo(a, prior, *k2),
    }
    t = a.test
    models = {m: _metrics(a.found[t], p[t]) for m, p in preds.items()}
    for row in models.values():
        row["gate"] = row["auc"] >= GATE_AUC and row["calibration_error"] < GATE_CALIBRATION
    return {
        "attempts": len(a.found),
        "test_attempts": int(t.sum()),
        "players": int(a.player.max()) + 1,
        "test_found_rate": round(100 * float(a.found[t].mean()), 2),
        "k_single": k1[0],
        "k_multi": list(k2),
        "models": models,
        "forgetting": forgetting(a, {i: n for i, n in names.items() if n in FORGET_THEMES}),
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Run H1a and write the report. Returns the exit code."""
    from premove_ml.tracking import git_commit, start_run

    p = argparse.ArgumentParser(
        prog="premove_ml.learner_models", description=__doc__.split("\n")[0]
    )
    p.add_argument("--attempts-dir", type=Path, default=DATA_DIR / "attempts" / "attempts-v1")
    args = p.parse_args(argv)
    start = time.monotonic()
    a, names = load(args.attempts_dir)
    report = {"version": VERSION, "months": list(MONTHS), **run(a, names), "commit": git_commit()}
    report["seconds"] = round(time.monotonic() - start, 1)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"learner-models-{VERSION}.json"
    path.write_text(json.dumps(report, indent=2) + "\n", "utf-8", newline="\n")
    with start_run("learner-models"):
        import mlflow

        mlflow.log_params({"version": VERSION, "commit": report["commit"], "slope": SLOPE})
        mlflow.log_metrics(
            {
                f"{m}_{k}": v
                for m, row in report["models"].items()
                for k, v in row.items()
                if k != "gate"
            }
        )
        mlflow.log_artifact(str(path))
    print(json.dumps({k: v for k, v in report.items() if k != "forgetting"}, indent=1))
    print(json.dumps(report["forgetting"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
