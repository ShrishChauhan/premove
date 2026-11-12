r"""Expected think time (E5): the eval-gap heuristic and a LightGBM model, on the line search sample.

Run from the repo root, after `premove_ml.think_lines`:

    uv run --package premove-ml python -m premove_ml.think_time train
    uv run --package premove-ml python -m premove_ml.think_time score --split test --final

The target is log1p(think seconds). Three methods share one split and one metric:

- budget: the median share of the move budget, (base + 40 x increment) / 40, for every move.
- heuristic: the same, with one share per criticality class (C5). The eval-gap baseline.
- lightgbm: an L1 model on the clock, ratings, phase, line search and board features.

Every method is capped at the clock left. The test split is read only with `--final`.
"""

import argparse
import json
import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import lightgbm as lgb
import numpy as np
import numpy.typing as npt
import pyarrow.parquet as pq

from premove_chess import CLOCK_BUCKET_LIMITS_S
from premove_ml.features import POSITION_COLUMNS
from premove_ml.paths import DATA_DIR, MLRUNS_DIR

MODEL_VERSION = "v1"
LINES_DIR = DATA_DIR / "think" / "lines-v1" / "2026-10"
MODEL_DIR = DATA_DIR / "models" / f"think-lgbm-{MODEL_VERSION}"
ESTIMATED_MOVES = 40
"""Lichess estimates a game at 40 moves, as `premove_chess.clock.move_budget_cs` does."""

CLASSES = ("forced", "obvious", "critical", "normal", "flexible")
PHASES = ("opening", "middlegame", "endgame")
SPEEDS = ("rapid", "classical")
CATEGORIES: dict[str, tuple[str, ...]] = {
    "phase": PHASES,
    "speed": SPEEDS,
    "criticality": CLASSES,
}
"""Text columns the model reads as category codes."""

EXCLUDED_COLUMNS = (
    "think_s",
    "uci",
    "clock_after_s",
    "eval_before_cp",
    "eval_before_mate",
    "eval_after_cp",
    "eval_after_mate",
    "result",
    "termination",
)
"""Never features. They describe the played move or the outcome, or exist only for players who
analyse their games on Lichess (Cowork review change 1). The line search replaces the evals."""

RAW_COLUMNS = (
    "clock_before_s",
    "opp_clock_s",
    "base_s",
    "inc_s",
    "ply",
    "mover_elo",
    "opp_elo",
    "pieces",
    "phase",
    "speed",
    "legal_moves",
    "criticality",
    "gap",
    "best_win",
    "prev_capture",
    *POSITION_COLUMNS,
)
DERIVED_COLUMNS = ("budget_s", "clock_share")
FEATURE_COLUMNS: tuple[str, ...] = RAW_COLUMNS + DERIVED_COLUMNS
"""Model inputs, in order. A guard test keeps `EXCLUDED_COLUMNS` out."""


def params(threads: int) -> dict[str, Any]:
    """Fixed LightGBM parameters. Deterministic: the same inputs give the same model."""
    return {
        "objective": "l1",
        "metric": "l1",
        "num_leaves": 63,
        "learning_rate": 0.05,
        "min_data_in_leaf": 100,
        "num_threads": threads,
        "seed": 0,
        "deterministic": True,
        "force_col_wise": True,
        "verbose": -1,
    }


@dataclass
class ThinkData:
    """One split as arrays, in shard order."""

    x: npt.NDArray[np.float32]
    """Rows by `FEATURE_COLUMNS`. Categories are codes, NaN where missing."""
    y: npt.NDArray[np.float32]
    """log1p(think seconds)."""
    think_s: npt.NDArray[np.float32]
    budget_s: npt.NDArray[np.float32]
    clock_s: npt.NDArray[np.float32]
    """The mover's clock before the move."""

    def column(self, name: str) -> npt.NDArray[np.float32]:
        """One feature column by name."""
        return self.x[:, FEATURE_COLUMNS.index(name)]

    def labels(self, name: str) -> npt.NDArray[np.str_]:
        """A category column as text."""
        codes = self.column(name)
        names = np.array(CATEGORIES[name] + ("missing",))
        return names[np.where(np.isnan(codes), len(names) - 1, codes).astype(np.int64)]


def _codes(values: Sequence[Any], names: tuple[str, ...]) -> npt.NDArray[np.float32]:
    index = {n: i for i, n in enumerate(names)}
    return np.array([index.get(v, np.nan) for v in values], dtype=np.float32)


def load_split(lines_dir: Path, split: str) -> ThinkData:
    """Read one split of the line search shards. Reads only the feature columns and think_s."""
    table = pq.read_table(lines_dir / split, columns=[*RAW_COLUMNS, "think_s"])
    n = table.num_rows
    x = np.empty((n, len(FEATURE_COLUMNS)), dtype=np.float32)
    for j, name in enumerate(RAW_COLUMNS):
        values = table.column(name)
        if name in CATEGORIES:
            x[:, j] = _codes(values.to_pylist(), CATEGORIES[name])
        else:
            x[:, j] = values.to_numpy(zero_copy_only=False).astype(np.float32)
    base, inc = x[:, RAW_COLUMNS.index("base_s")], x[:, RAW_COLUMNS.index("inc_s")]
    clock = x[:, RAW_COLUMNS.index("clock_before_s")]
    budget = (base + ESTIMATED_MOVES * inc) / ESTIMATED_MOVES
    x[:, FEATURE_COLUMNS.index("budget_s")] = budget
    x[:, FEATURE_COLUMNS.index("clock_share")] = clock / budget
    think = table.column("think_s").to_numpy(zero_copy_only=False).astype(np.float32)
    return ThinkData(x, np.log1p(think), think, budget, clock)


def fit_heuristic(
    kinds: npt.NDArray[Any], think_s: npt.NDArray[Any], budget_s: npt.NDArray[Any]
) -> dict[str, float]:
    """One share of the move budget per criticality class: the median of think / budget.

    Args:
        kinds: Class codes by `CLASSES`.
        think_s: Seconds spent.
        budget_s: Move budget in seconds.

    Returns:
        Share per class. A class with no rows gets the median over all rows.
    """
    share = think_s / budget_s
    overall = float(np.median(share))
    return {
        name: float(np.median(share[kinds == i])) if np.any(kinds == i) else overall
        for i, name in enumerate(CLASSES)
    }


def predict_heuristic(
    shares: Mapping[str, float],
    kinds: npt.NDArray[Any],
    budget_s: npt.NDArray[Any],
    clock_s: npt.NDArray[Any],
) -> npt.NDArray[np.float64]:
    """log1p of min(share of the class x budget, clock left)."""
    by_code = np.array([shares[c] for c in CLASSES])
    seconds = by_code[np.asarray(kinds, dtype=np.int64)] * budget_s
    capped = np.minimum(seconds, np.maximum(clock_s, 0))
    return np.log1p(np.asarray(capped, dtype=np.float64))


def _kinds(data: ThinkData) -> npt.NDArray[np.int64]:
    codes = data.column("criticality")
    # A position without lines has no class. It counts as normal.
    return np.where(np.isnan(codes), CLASSES.index("normal"), codes).astype(np.int64)


def train_model(train: ThinkData, valid: ThinkData, rounds: int, threads: int) -> lgb.Booster:
    """Fit the L1 model on train, with early stopping on validation."""
    categorical = [FEATURE_COLUMNS.index(c) for c in CATEGORIES]
    names = list(FEATURE_COLUMNS)
    train_set = lgb.Dataset(
        train.x, train.y, feature_name=names, categorical_feature=categorical, free_raw_data=False
    )
    valid_set = lgb.Dataset(valid.x, valid.y, reference=train_set)
    return lgb.train(
        params(threads),
        train_set,
        num_boost_round=rounds,
        valid_sets=[valid_set],
        callbacks=[lgb.early_stopping(100, verbose=False)],
    )


def predict_model(model: lgb.Booster, data: ThinkData) -> npt.NDArray[np.float64]:
    """log1p seconds, capped at the clock left."""
    pred = np.asarray(model.predict(data.x, num_iteration=model.best_iteration), dtype=np.float64)
    return np.clip(pred, 0, np.log1p(np.maximum(data.clock_s, 0)))


def clock_bucket(clock_s: npt.NDArray[Any]) -> npt.NDArray[np.str_]:
    """The chess-core clock buckets: under 30 s, 30 to 120 s, over 120 s."""
    low, high = CLOCK_BUCKET_LIMITS_S
    return np.where(clock_s < low, "under-30s", np.where(clock_s <= high, "30-120s", "over-120s"))


def _summary(
    pred: npt.NDArray[Any], data: ThinkData, mask: npt.NDArray[np.bool_]
) -> dict[str, Any]:
    actual, guess = data.y[mask], pred[mask]
    seconds = np.abs(np.expm1(guess) - data.think_s[mask])
    return {
        "rows": int(mask.sum()),
        "mean_actual": round(float(np.mean(actual)), 4),
        "mean_pred": round(float(np.mean(guess)), 4),
        "mae_log": round(float(np.mean(np.abs(actual - guess))), 4),
        "median_abs_s": round(float(np.median(seconds)), 2),
    }


def report(preds: Mapping[str, npt.NDArray[Any]], data: ThinkData) -> dict[str, Any]:
    """MAE on log1p seconds, plus calibration by phase, speed and clock bucket, per method.

    Each group row has rows, mean actual and mean predicted log1p seconds, MAE and the median
    absolute error in seconds (Cowork review change 4).
    """
    groups = {
        "phase": data.labels("phase"),
        "speed": data.labels("speed"),
        "clock": clock_bucket(data.clock_s),
    }
    methods = {}
    for name, pred in preds.items():
        everything = np.ones(len(data.y), dtype=np.bool_)
        out = _summary(pred, data, everything)
        for group, labels in groups.items():
            out[group] = {str(v): _summary(pred, data, labels == v) for v in np.unique(labels)}
        methods[name] = out
    return {"rows": len(data.y), "methods": methods}


def _methods(model_dir: Path, data: ThinkData) -> dict[str, npt.NDArray[Any]]:
    saved = json.loads((model_dir / "heuristic.json").read_text("utf-8"))
    model = lgb.Booster(model_file=str(model_dir / "model.txt"))
    kinds = _kinds(data)
    budget_only = dict.fromkeys(CLASSES, saved["budget_share"])
    return {
        "budget": predict_heuristic(budget_only, kinds, data.budget_s, data.clock_s),
        "heuristic": predict_heuristic(saved["shares"], kinds, data.budget_s, data.clock_s),
        "lightgbm": predict_model(model, data),
    }


def train(lines_dir: Path, model_dir: Path, rounds: int, threads: int) -> dict[str, Any]:
    """Fit the heuristic shares and the model. Write `heuristic.json` and `model.txt`."""
    start = time.monotonic()
    data, valid = load_split(lines_dir, "train"), load_split(lines_dir, "validation")
    shares = fit_heuristic(_kinds(data), data.think_s, data.budget_s)
    budget_share = float(np.median(data.think_s / data.budget_s))
    model = train_model(data, valid, rounds, threads)
    model_dir.mkdir(parents=True, exist_ok=True)
    model.save_model(str(model_dir / "model.txt"), num_iteration=model.best_iteration)
    heuristic = {"shares": shares, "budget_share": budget_share}
    (model_dir / "heuristic.json").write_text(json.dumps(heuristic, indent=2) + "\n", "utf-8")
    gains = model.feature_importance("gain")
    top = sorted(zip(FEATURE_COLUMNS, gains, strict=True), key=lambda p: -p[1])[:10]
    info = {
        "model_version": MODEL_VERSION,
        "train_rows": len(data.y),
        "best_iteration": model.best_iteration,
        "seconds": round(time.monotonic() - start, 1),
        "top_gain": [name for name, _ in top],
        **heuristic,
    }
    (model_dir / "info.json").write_text(json.dumps(info, indent=2) + "\n", "utf-8")
    return info


def score(lines_dir: Path, model_dir: Path, split: str) -> dict[str, Any]:
    """Score all three methods on one split."""
    data = load_split(lines_dir, split)
    out = report(_methods(model_dir, data), data)
    return {"split": split, **out}


def _table(result: Mapping[str, Any]) -> str:
    lines = [
        "| Method | MAE log1p s | Median abs s | Mean pred | Mean actual |",
        "|---|---|---|---|---|",
    ]
    for name, m in result["methods"].items():
        lines.append(
            f"| {name} | {m['mae_log']:.4f} | {m['median_abs_s']:.1f} | {m['mean_pred']:.3f} | "
            f"{m['mean_actual']:.3f} |"
        )
    for group in ("phase", "clock", "speed"):
        lines.append(f"\nBy {group}: MAE log1p s, median abs s")
        for name, m in result["methods"].items():
            cells = ", ".join(
                f"{k} {v['mae_log']:.3f} / {v['median_abs_s']:.1f} s" for k, v in m[group].items()
            )
            lines.append(f"- {name}: {cells}")
    return "\n".join(lines)


def _log_mlflow(mlruns_dir: Path, info: Mapping[str, Any], result: Mapping[str, Any]) -> str:
    import mlflow

    from premove_ml.tracking import start_run

    with start_run("think-time", mlruns_dir) as run:
        mlflow.log_params(
            {
                "model_version": info["model_version"],
                "train_rows": info["train_rows"],
                "best_iteration": info["best_iteration"],
                "shares": json.dumps(info["shares"]),
                "lines_dir": info["lines_dir"],
            }
        )
        for name, m in result["methods"].items():
            mlflow.log_metric(f"{result['split']}_{name}_mae_log", m["mae_log"])
            mlflow.log_metric(f"{result['split']}_{name}_median_abs_s", m["median_abs_s"])
        return str(run.info.run_id)


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("train", "score"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--lines-dir", type=Path, default=LINES_DIR)
        cmd.add_argument("--model-dir", type=Path, default=MODEL_DIR)
        cmd.add_argument("--data-dir", type=Path, default=DATA_DIR, help="reports go to eval/")
    train_cmd = sub.choices["train"]
    train_cmd.add_argument("--rounds", type=int, default=2000)
    train_cmd.add_argument("--threads", type=int, default=2)
    train_cmd.add_argument("--mlruns-dir", type=Path, default=MLRUNS_DIR)
    train_cmd.add_argument("--no-mlflow", action="store_true")
    score_cmd = sub.choices["score"]
    score_cmd.add_argument("--split", default="validation", choices=["validation", "test"])
    score_cmd.add_argument("--final", action="store_true", help="allow the test split")
    return parser.parse_args(argv)


def _write_report(data_dir: Path, result: Mapping[str, Any]) -> Path:
    out = data_dir / "eval" / f"think-time-{result['split']}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n", "utf-8")
    return out


def main(argv: Sequence[str] | None = None) -> int:
    """Run `train` or `score`.

    Returns:
        0 on success, 1 when the shards are missing, 2 for the test split without --final.
    """
    args = _parse_args(argv)
    if not (args.lines_dir / "validation").exists():
        print(f"error: {args.lines_dir} has no shards. Run think_lines first.", file=sys.stderr)
        return 1
    if args.command == "score":
        if args.split == "test" and not args.final:
            print("error: the test split is for the final number. Pass --final.", file=sys.stderr)
            return 2
        result = score(args.lines_dir, args.model_dir, args.split)
        path = _write_report(args.data_dir, result)
        print(_table(result))
        print(f"{result['split']}: {result['rows']:,} positions. Wrote {path}.")
        return 0

    info = train(args.lines_dir, args.model_dir, args.rounds, args.threads)
    result = score(args.lines_dir, args.model_dir, "validation")
    path = _write_report(args.data_dir, result)
    print(_table(result))
    print(f"Trained on {info['train_rows']:,} rows in {info['seconds']} s. Wrote {path}.")
    print(f"Best iteration {info['best_iteration']}. Top gain: {', '.join(info['top_gain'])}.")
    if not args.no_mlflow:
        run_id = _log_mlflow(args.mlruns_dir, {**info, "lines_dir": str(args.lines_dir)}, result)
        print(f"MLflow run {run_id} (experiment think-time).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
