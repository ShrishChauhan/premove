"""Place a player in a style type from their first few games, and compare with simple rules.

The true label comes from the player's later games only, so no game is on both sides. Models
learn on build players. Validation players pick the model. Test players give the final number,
once, with `--final`.

    uv run --package premove-ml python -m premove_ml.kaggle_run push --job placing --user <name>
"""

import argparse
import json
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import lightgbm as lgb
import numpy as np
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from premove_ml import player_styles as ps
from premove_ml import player_types as pt
from premove_ml.paths import DATA_DIR, MLRUNS_DIR

VERSION = "v1"
OUT_DIR = DATA_DIR / "player-types"
FIRST_GAMES = (5, 10, 20, 30, 50)
LATER_GAMES = 60
"""Games after the first 50 that a player needs for a label."""
BOOTSTRAPS = 1000
BASELINE = "nearest"
SURE = 0.7
"""Top probability from which the model counts as sure."""


def _measures(means: np.ndarray, space: pt.Space) -> np.ndarray:
    """Model inputs: every adjusted measure plus the style axes."""
    return np.column_stack([means, space(means)])


def _aligned(raw: np.ndarray, classes: np.ndarray, k: int) -> np.ndarray:
    out = np.zeros((len(raw), k))
    out[:, classes] = raw
    return out


def predict(
    early: Mapping[str, np.ndarray],
    context: Mapping[str, np.ndarray],
    later: np.ndarray,
    label: np.ndarray,
    space: pt.Space,
    method: str,
    types: np.ndarray,
) -> dict[str, np.ndarray]:
    """Fit every method on build players and score the held players.

    Args:
        early: `build` and `held` measure means over the first games.
        context: `build` and `held` rating and time control means.
        later: Build players' place in style space from their later games.
        label: Build players' type from their later games.
        space: The style space.
        method: `archetypes` or `kmeans`.
        types: The type positions.

    Returns:
        Scores per held player and type, for each method. The highest score is the guess.
    """
    k = len(types)
    a, b = _measures(early["build"], space), _measures(early["held"], space)
    fill_a, fill_b = np.nan_to_num(a), np.nan_to_num(b)
    out = {"most_common": np.tile(np.bincount(label, minlength=k) / len(label), (len(b), 1))}
    known = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000))
    known.fit(context["build"], label)
    out["rating_and_clock"] = _aligned(known.predict_proba(context["held"]), known.classes_, k)
    out[BASELINE] = np.eye(k)[pt.assign(method, space(early["held"]), types)]
    # Few games give extreme values. The regression pulls them to where later games land.
    pull = Ridge(1.0).fit(space(early["build"]), later)
    pulled = pull.predict(space(early["held"])).reshape(len(b), -1)
    out["nearest_shrunk"] = np.eye(k)[pt.assign(method, pulled, types)]
    logistic = make_pipeline(StandardScaler(), LogisticRegression(C=0.1, max_iter=3000))
    logistic.fit(fill_a, label)
    out["logistic"] = _aligned(logistic.predict_proba(fill_b), logistic.classes_, k)
    trees = lgb.LGBMClassifier(
        n_estimators=250,
        learning_rate=0.04,
        num_leaves=15,
        min_child_samples=40,
        colsample_bytree=0.6,
        subsample=0.8,
        subsample_freq=1,
        reg_lambda=5.0,
        random_state=ps.SEED,
        verbose=-1,
    ).fit(a, label)
    out["lightgbm"] = _aligned(np.asarray(trees.predict_proba(b)), trees.classes_, k)
    return out


def score(scores: Mapping[str, np.ndarray], truth: np.ndarray) -> dict[str, Any]:
    """Accuracy, top-two accuracy, and the gain over the baseline with a 95% range by player."""
    rng = np.random.default_rng(ps.SEED)
    draws = rng.integers(0, len(truth), (BOOTSTRAPS, len(truth)))
    base = scores[BASELINE].argmax(axis=1) == truth
    out = {}
    for name, s in scores.items():
        right = s.argmax(axis=1) == truth
        gain = (right.astype(float) - base)[draws].mean(axis=1)
        top = np.argsort(-s, axis=1)[:, :2]
        row: dict[str, Any] = {
            "accuracy": round(float(right.mean()), 3),
            "gain": round(float(right.mean() - base.mean()), 3),
            "gain_range": np.round(np.quantile(gain, [0.025, 0.975]), 3).tolist(),
        }
        if name in ("most_common", "rating_and_clock", "logistic", "lightgbm"):
            row["top_two"] = round(float((top == truth[:, None]).any(axis=1).mean()), 3)
            picked = s[np.arange(len(truth)), truth]
            row["log_loss"] = round(float(-np.log(np.clip(picked, 1e-6, 1)).mean()), 3)
            sure = s.max(axis=1) >= SURE
            row["sure_share"] = round(float(sure.mean()), 3)
            row["sure_accuracy"] = round(float(right[sure].mean()), 3) if sure.any() else None
        out[name] = row
    return out


def study(table: Path, method: str, k: int, final: bool) -> dict[str, Any]:
    """Score every method at each number of first games."""
    games = ps.load(table)
    players = len(games.ids)
    split = np.array([ps.split_of_player(i) for i in games.ids])
    build = split == "build"
    values = ps.adjust(games, build[games.player])
    count = np.bincount(games.player, minlength=players)
    half = ps.split_half(games.player, values, ps.shuffled_rank(games.player), build, ps.HALF)[0]
    everything = ps.player_means(games.player, values, np.ones(len(values), bool), players)
    space = pt.Space(everything[build], half >= ps.MIN_RELIABILITY)
    types = pt.final_types(method, space(everything[build]), k)

    order = ps.rank_by(games.player, games.when)
    cut = max(FIRST_GAMES)
    usable = count >= cut + LATER_GAMES
    held = usable & (split == ("test" if final else "validation"))
    build = build & usable
    later = space(ps.player_means(games.player, values, order >= cut, players))
    label = pt.assign(method, later, types)
    report: dict[str, Any] = {
        "method": method,
        "k": k,
        "held_split": "test" if final else "validation",
        "players": {"build": int(build.sum()), "held": int(held.sum())},
        "types": np.round(types, 3).tolist(),
        "share": np.round(np.bincount(label[held], minlength=k) / held.sum(), 3).tolist(),
        "by_games": {},
        "grid_same_code": {},
    }
    for n in FIRST_GAMES:
        first = order < n
        early = ps.player_means(games.player, values, first, players)
        known = ps.player_means(games.player, games.context[:, [1, 8, 10]], first, players)
        got = predict(
            {"build": early[build], "held": early[held]},
            {"build": known[build], "held": known[held]},
            later[build],
            label[build],
            space,
            method,
            types,
        )
        report["by_games"][str(n)] = score(got, label[held])
        # The 16-type grid of the skill-tree design: one letter per axis, cut at the median.
        middle = np.median(later[build], axis=0)
        same = (space(early[held]) > middle) == (later[held] > middle)
        report["grid_same_code"][str(n)] = round(float(same.all(axis=1).mean()), 3)
    return report


def log_manifest(manifest: Mapping[str, Any], mlruns_dir: Path) -> None:
    """Log one MLflow run in the `player-classifier` experiment from a finished report."""
    import mlflow

    from premove_ml.tracking import start_run

    with start_run("player-classifier", mlruns_dir):
        mlflow.log_params({p: manifest[p] for p in ("version", "commit", "method", "k")})
        mlflow.log_params({"held_split": manifest["held_split"]})
        for n, rows in manifest["by_games"].items():
            for name, row in rows.items():
                mlflow.log_metric(f"{name}_accuracy", row["accuracy"], step=int(n))
        mlflow.log_dict(dict(manifest), "report.json")


def main(argv: list[str] | None = None) -> int:
    """Run the classifier study and write `manifest.json`."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--games", type=Path, required=True, help="player-games.parquet")
    parser.add_argument("--method", choices=["archetypes", "kmeans"], default="kmeans")
    parser.add_argument("--types", type=int, default=6, help="number of types")
    parser.add_argument("--final", action="store_true", help="score the test players. Once")
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    parser.add_argument("--workers", type=int, default=2, help="unused, the kernel passes it")
    parser.add_argument("--commit", default="unknown")
    parser.add_argument("--no-mlflow", action="store_true")
    parser.add_argument("--mlruns-dir", type=Path, default=MLRUNS_DIR)
    args = parser.parse_args(argv)
    if not args.games.exists():
        print(f"error: {args.games} is missing. Run player_games first.", file=sys.stderr)
        return 1
    started = time.perf_counter()
    report = {"version": VERSION, "commit": args.commit}
    report |= study(args.games, args.method, args.types, args.final)
    report["seconds"] = round(time.perf_counter() - started, 1)
    out = args.out_dir / f"placing-{VERSION}-{report['held_split']}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "manifest.json").write_text(json.dumps(report) + "\n", "utf-8", newline="\n")
    for n, rows in report["by_games"].items():
        print(n, {name: row["accuracy"] for name, row in rows.items()})
    if not args.no_mlflow:
        log_manifest(report, args.mlruns_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
