r"""Blunder risk (E6): two logistic baselines and two LightGBM models, on the line search sample.

Run from the repo root, after `premove_ml.blunder_labels`:

    uv run --package premove-ml python -m premove_ml.blunder_risk train
    uv run --package premove-ml python -m premove_ml.blunder_risk score --split test --final

The target is the blunder label: the mover loses 15 win-chance points or more. Four methods
share one split and one metric set (AUC, log loss, top-10% rate and lift):

- rating: logistic regression on the mover's rating.
- rating_clock: logistic regression on the rating, log clock left and log clock share.
- lightgbm_noclock: LightGBM without any clock input. Sessions replay positions with no game
  clock, so the session generator can only use this one (Cowork review change 1).
- lightgbm: LightGBM on the E5 think-time features, clock included.

Each method gets a paired bootstrap of its AUC gap to rating_clock. The test split is read only
with `--final`.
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

from premove_ml import think_time
from premove_ml.paths import DATA_DIR, MLRUNS_DIR
from premove_ml.think_time import CATEGORIES, FEATURE_COLUMNS, LINES_DIR, ThinkData, clock_bucket

EPS = 1e-7
"""Probabilities are clipped to [EPS, 1 - EPS] before the log loss."""


def _sigmoid(z: npt.NDArray[np.float64]) -> npt.NDArray[np.float64]:
    return np.asarray(1 / (1 + np.exp(-np.clip(z, -30, 30))), dtype=np.float64)


@dataclass(frozen=True)
class LogisticModel:
    """Logistic regression on standardized columns."""

    mean: tuple[float, ...]
    scale: tuple[float, ...]
    weights: tuple[float, ...]
    """Per standardized column."""
    bias: float

    def predict(self, x: npt.NDArray[Any]) -> npt.NDArray[np.float64]:
        """Blunder probability per row."""
        z = (np.asarray(x, dtype=np.float64) - self.mean) / self.scale
        return _sigmoid(z @ np.array(self.weights) + self.bias)

    def coef(self) -> tuple[list[float], float]:
        """Weights and bias in the original column units."""
        w = np.array(self.weights) / np.array(self.scale)
        return w.tolist(), float(self.bias - np.sum(w * np.array(self.mean)))

    def to_json(self) -> dict[str, Any]:
        """Plain numbers, for `logistic.json`."""
        return {"mean": self.mean, "scale": self.scale, "weights": self.weights, "bias": self.bias}

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "LogisticModel":
        """The inverse of `to_json`."""
        return cls(tuple(data["mean"]), tuple(data["scale"]), tuple(data["weights"]), data["bias"])


def fit_logistic(
    x: npt.NDArray[Any], y: npt.NDArray[Any], l2: float = 1e-4, steps: int = 50
) -> LogisticModel:
    """Fit by Newton steps (IRLS). Deterministic: no random start, no sampling.

    Args:
        x: Rows by columns. Each column is standardized first.
        y: 0 or 1 per row.
        l2: Ridge penalty on the weights per row, not on the bias. It keeps a step finite
            when a column separates the classes.
        steps: Upper limit. The fit stops when no coefficient moves more than 1e-10.
    """
    x = np.asarray(x, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    mean, scale = x.mean(axis=0), x.std(axis=0)
    scale = np.where(scale > 0, scale, 1.0)
    design = np.column_stack([(x - mean) / scale, np.ones(len(y))])
    n, k = design.shape
    penalty = np.diag([l2 * n] * (k - 1) + [0.0])
    beta = np.zeros(k)
    for _ in range(steps):
        p = _sigmoid(design @ beta)
        grad = design.T @ (p - y) + penalty @ beta
        hess = design.T @ (design * (p * (1 - p))[:, None]) + penalty
        step = np.linalg.solve(hess, grad)
        beta -= step
        if np.max(np.abs(step)) < 1e-10:
            break
    return LogisticModel(
        tuple(mean.tolist()), tuple(scale.tolist()), tuple(beta[:-1].tolist()), float(beta[-1])
    )


def auc(y: npt.NDArray[Any], score: npt.NDArray[Any]) -> float:
    """Area under the ROC curve from average ranks, so ties count half. NaN with one class."""
    y = np.asarray(y).astype(bool)
    pos = int(y.sum())
    neg = len(y) - pos
    if pos == 0 or neg == 0:
        return float("nan")
    _, inverse, counts = np.unique(score, return_inverse=True, return_counts=True)
    ends = np.cumsum(counts)
    ranks = (ends - (counts - 1) / 2)[inverse]
    return float((ranks[y].sum() - pos * (pos + 1) / 2) / (pos * neg))


def log_loss(y: npt.NDArray[Any], p: npt.NDArray[Any]) -> float:
    """Mean binary cross-entropy, with p clipped to [EPS, 1 - EPS]."""
    y = np.asarray(y, dtype=np.float64)
    p = np.clip(np.asarray(p, dtype=np.float64), EPS, 1 - EPS)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def top_rate(
    y: npt.NDArray[Any], score: npt.NDArray[Any], share: float = 0.1
) -> tuple[float, float]:
    """Blunder rate among the top `share` of rows by score, and its lift over the base rate.

    Lift is the product number (Cowork change 3): flagged positions are N times likelier
    to be blunders. Ties at the cut follow a stable sort of the row order.
    """
    y = np.asarray(y, dtype=np.float64)
    n = max(1, round(len(y) * share))
    order = np.argsort(-np.asarray(score, dtype=np.float64), kind="stable")[:n]
    rate = float(y[order].mean())
    base = float(y.mean())
    return rate, (rate / base if base > 0 else float("nan"))


def paired_bootstrap_auc(
    y: npt.NDArray[Any],
    score_a: npt.NDArray[Any],
    score_b: npt.NDArray[Any],
    resamples: int = 1000,
    seed: int = 0,
) -> tuple[float, float, float]:
    """AUC(a) - AUC(b) and its 95% percentile interval (Cowork change 2).

    Each resample draws the same rows for both methods, so the interval is for the gap.
    A resample with one class only is skipped.

    Returns:
        The difference on all rows, then the 2.5% and 97.5% percentiles.
    """
    y = np.asarray(y)
    rng = np.random.default_rng(seed)
    diffs = []
    for _ in range(resamples):
        idx = rng.integers(0, len(y), len(y))
        d = auc(y[idx], score_a[idx]) - auc(y[idx], score_b[idx])
        if not np.isnan(d):
            diffs.append(d)
    low, high = np.percentile(diffs, [2.5, 97.5])
    return auc(y, score_a) - auc(y, score_b), float(low), float(high)


# data, models and report (part 2)

MODEL_VERSION = "v1"
LABELS_DIR = DATA_DIR / "blunder" / "labels-v1" / "2026-10"
MODEL_DIR = DATA_DIR / "models" / f"blunder-lgbm-{MODEL_VERSION}"
CLOCK_COLUMNS = ("clock_before_s", "opp_clock_s", "base_s", "inc_s", "budget_s", "clock_share")
"""Every clock input. A position replayed in a session has none of them."""
NOCLOCK_COLUMNS = tuple(c for c in FEATURE_COLUMNS if c not in CLOCK_COLUMNS)
BASELINES = ("rating", "rating_clock")
METHODS = (*BASELINES, "lightgbm_noclock", "lightgbm")
REFERENCE = "rating_clock"
"""The baseline every other method is compared with in the bootstrap."""
RATING_EDGES = (1800, 2000, 2200)
RATING_BANDS = ("1600-1799", "1800-1999", "2000-2199", "2200+")
WIN_EDGES = (20, 40, 60, 80)
WIN_BANDS = ("0-20", "20-40", "40-60", "60-80", "80-100")
"""Bands of the mover's best-line win chance, in points. 100 falls in the top band."""
TOP_SHARE = 0.1


@dataclass
class BlunderData:
    """One split: the E5 feature matrix and the blunder labels, in line shard order."""

    features: ThinkData
    y: npt.NDArray[np.float64]
    """1.0 for a blunder."""

    def column(self, name: str) -> npt.NDArray[np.float32]:
        """One feature column by name."""
        return self.features.column(name)

    def matrix(self, columns: Sequence[str]) -> npt.NDArray[np.float32]:
        """The feature columns in the given order."""
        return self.features.x[:, [FEATURE_COLUMNS.index(c) for c in columns]]


def load_split(lines_dir: Path, labels_dir: Path, split: str) -> BlunderData:
    """Read one split. The label keys must equal the line shard keys row by row.

    Raises:
        ValueError: The labels do not match the line shards. Rerun `blunder_labels`.
    """
    features = think_time.load_split(lines_dir, split)
    keys = pq.read_table(lines_dir / split, columns=["game_id", "ply"])
    labels = pq.read_table(labels_dir / f"{split}.parquet")
    same = keys.num_rows == labels.num_rows and all(
        keys.column(c).to_pylist() == labels.column(c).to_pylist() for c in ("game_id", "ply")
    )
    if not same:
        raise ValueError(f"The {split} labels do not match the line shards. Rerun blunder_labels.")
    y = labels.column("blunder").to_numpy(zero_copy_only=False).astype(np.float64)
    return BlunderData(features, y)


def baseline_columns(data: BlunderData, kind: str) -> npt.NDArray[np.float64]:
    """Inputs of a logistic baseline: rating, then log clock and log clock share."""
    elo = data.column("mover_elo").astype(np.float64)
    if kind == "rating":
        return elo[:, None]
    clock = np.log1p(np.maximum(data.column("clock_before_s"), 0)).astype(np.float64)
    share = np.log1p(np.maximum(data.column("clock_share"), 0)).astype(np.float64)
    return np.column_stack([elo, clock, share])


def rating_band(elo: npt.NDArray[Any]) -> npt.NDArray[np.str_]:
    """Mover rating bands of 200 points. Every row is rated 1600 or more."""
    bands: npt.NDArray[np.str_] = np.array(RATING_BANDS)[np.digitize(elo, RATING_EDGES)]
    return bands


def win_band(best_win: npt.NDArray[Any]) -> npt.NDArray[np.str_]:
    """Bands of 20 points of the mover's best-line win chance. NaN (no lines) is "missing".

    A blunder needs a 15 point drop, which the win-chance curve allows mostly near 50.
    Within one band that curve is nearly flat, so AUC there measures what the model adds.
    """
    names = np.array((*WIN_BANDS, "missing"))
    index = np.where(np.isnan(best_win), len(WIN_BANDS), np.digitize(best_win, WIN_EDGES))
    bands: npt.NDArray[np.str_] = names[index]
    return bands


def params(threads: int) -> dict[str, Any]:
    """Fixed LightGBM parameters. No class weights, so the probabilities stay calibrated."""
    return {
        "objective": "binary",
        "metric": "binary_logloss",
        "num_leaves": 31,
        "learning_rate": 0.05,
        "min_data_in_leaf": 200,
        "num_threads": threads,
        "seed": 0,
        "deterministic": True,
        "force_col_wise": True,
        "verbose": -1,
    }


def train_model(
    train: BlunderData, valid: BlunderData, columns: Sequence[str], rounds: int, threads: int
) -> lgb.Booster:
    """Fit on train with early stopping on validation log loss."""
    categorical = [i for i, c in enumerate(columns) if c in CATEGORIES]
    train_set = lgb.Dataset(
        train.matrix(columns),
        train.y,
        feature_name=list(columns),
        categorical_feature=categorical,
        free_raw_data=False,
    )
    valid_set = lgb.Dataset(valid.matrix(columns), valid.y, reference=train_set)
    return lgb.train(
        params(threads),
        train_set,
        num_boost_round=rounds,
        valid_sets=[valid_set],
        callbacks=[lgb.early_stopping(100, verbose=False)],
    )


def predict_model(
    model: lgb.Booster, data: BlunderData, columns: Sequence[str]
) -> npt.NDArray[np.float64]:
    """Blunder probability per row."""
    pred = model.predict(data.matrix(columns), num_iteration=model.best_iteration)
    return np.asarray(pred, dtype=np.float64)


def _summary(y: npt.NDArray[Any], p: npt.NDArray[Any]) -> dict[str, Any]:
    return {
        "rows": len(y),
        "rate": round(float(np.mean(y)), 4),
        "mean_pred": round(float(np.mean(p)), 4),
        "auc": round(auc(y, p), 4),
        "log_loss": round(log_loss(y, p), 4),
        "lift": round(top_rate(y, p, TOP_SHARE)[1], 2),
    }


def report(
    preds: Mapping[str, npt.NDArray[Any]], data: BlunderData, resamples: int = 1000
) -> dict[str, Any]:
    """Metrics per method, calibration by group and the bootstrap gap to `REFERENCE`.

    Each group row has rows, actual rate, mean prediction, AUC, log loss and top-10% lift
    within the group.
    """
    groups = {
        "phase": data.features.labels("phase"),
        "speed": data.features.labels("speed"),
        "clock": clock_bucket(data.features.clock_s),
        "rating": rating_band(data.column("mover_elo")),
        "win": win_band(data.column("best_win")),
    }
    methods: dict[str, Any] = {}
    for name, pred in preds.items():
        out = _summary(data.y, pred)
        rate, lift = top_rate(data.y, pred, TOP_SHARE)
        out |= {"top10_rate": round(rate, 4), "lift": round(lift, 2)}
        for group, labels in groups.items():
            out[group] = {
                str(v): _summary(data.y[labels == v], pred[labels == v]) for v in np.unique(labels)
            }
        if name != REFERENCE and REFERENCE in preds:
            diff, low, high = paired_bootstrap_auc(
                data.y, pred, preds[REFERENCE], resamples=resamples, seed=0
            )
            out[f"vs_{REFERENCE}"] = {
                "auc_diff": round(diff, 4),
                "low": round(low, 4),
                "high": round(high, 4),
                "beats": bool(low > 0),
            }
        methods[name] = out
    return {"rows": len(data.y), "base_rate": round(float(np.mean(data.y)), 4), "methods": methods}


def _methods(model_dir: Path, data: BlunderData) -> dict[str, npt.NDArray[Any]]:
    saved = json.loads((model_dir / "logistic.json").read_text("utf-8"))
    out = {
        k: LogisticModel.from_json(saved[k]).predict(baseline_columns(data, k)) for k in BASELINES
    }
    noclock = lgb.Booster(model_file=str(model_dir / "model-noclock.txt"))
    full = lgb.Booster(model_file=str(model_dir / "model.txt"))
    out["lightgbm_noclock"] = predict_model(noclock, data, NOCLOCK_COLUMNS)
    out["lightgbm"] = predict_model(full, data, FEATURE_COLUMNS)
    return out


def _top_gain(model: lgb.Booster, columns: Sequence[str]) -> list[str]:
    gains = model.feature_importance("gain")
    return [n for n, _ in sorted(zip(columns, gains, strict=True), key=lambda p: -p[1])[:10]]


def train(
    lines_dir: Path, labels_dir: Path, model_dir: Path, rounds: int, threads: int
) -> dict[str, Any]:
    """Fit both baselines and both models. Write `logistic.json`, the models and `info.json`."""
    start = time.monotonic()
    data = load_split(lines_dir, labels_dir, "train")
    valid = load_split(lines_dir, labels_dir, "validation")
    logistic = {k: fit_logistic(baseline_columns(data, k), data.y).to_json() for k in BASELINES}
    model_dir.mkdir(parents=True, exist_ok=True)
    (model_dir / "logistic.json").write_text(json.dumps(logistic, indent=2) + "\n", "utf-8")
    info: dict[str, Any] = {
        "model_version": MODEL_VERSION,
        "train_rows": len(data.y),
        "train_positives": int(data.y.sum()),
    }
    for name, columns, file in (
        ("lightgbm_noclock", NOCLOCK_COLUMNS, "model-noclock.txt"),
        ("lightgbm", FEATURE_COLUMNS, "model.txt"),
    ):
        model = train_model(data, valid, columns, rounds, threads)
        model.save_model(str(model_dir / file), num_iteration=model.best_iteration)
        info[name] = {"best_iteration": model.best_iteration, "top_gain": _top_gain(model, columns)}
    info["seconds"] = round(time.monotonic() - start, 1)
    (model_dir / "info.json").write_text(json.dumps(info, indent=2) + "\n", "utf-8")
    return info


def score(
    lines_dir: Path, labels_dir: Path, model_dir: Path, split: str, resamples: int
) -> dict[str, Any]:
    """Score all four methods on one split."""
    data = load_split(lines_dir, labels_dir, split)
    return {"split": split, **report(_methods(model_dir, data), data, resamples)}


def _table(result: Mapping[str, Any]) -> str:
    lines = [
        f"| Method | AUC | Log loss | Top 10% rate | Lift | AUC - {REFERENCE} (95%) |",
        "|---|---|---|---|---|---|",
    ]
    for name, m in result["methods"].items():
        gap = m.get(f"vs_{REFERENCE}")
        cell = f"{gap['auc_diff']:+.4f} ({gap['low']:+.4f}, {gap['high']:+.4f})" if gap else "-"
        lines.append(
            f"| {name} | {m['auc']:.4f} | {m['log_loss']:.4f} | {m['top10_rate']:.3f} | "
            f"{m['lift']:.2f} | {cell} |"
        )
    for group in ("phase", "clock", "rating", "speed", "win"):
        lines.append(f"\nBy {group}: rows, AUC, lift, mean predicted / actual rate")
        for name, m in result["methods"].items():
            cells = ", ".join(
                f"{k} {v['rows']} {v['auc']:.3f} {v['lift']:.2f} {v['mean_pred']:.3f}/{v['rate']:.3f}"
                for k, v in m[group].items()
            )
            lines.append(f"- {name}: {cells}")
    return "\n".join(lines)


def _log_mlflow(mlruns_dir: Path, info: Mapping[str, Any], result: Mapping[str, Any]) -> str:
    import mlflow

    from premove_ml.tracking import start_run

    with start_run("blunder-risk", mlruns_dir) as run:
        mlflow.log_params(
            {
                "model_version": info["model_version"],
                "train_rows": info["train_rows"],
                "train_positives": info["train_positives"],
                "best_iteration": info["lightgbm"]["best_iteration"],
                "best_iteration_noclock": info["lightgbm_noclock"]["best_iteration"],
                "lines_dir": info["lines_dir"],
                "labels_dir": info["labels_dir"],
            }
        )
        for name, m in result["methods"].items():
            for metric in ("auc", "log_loss", "lift"):
                mlflow.log_metric(f"{result['split']}_{name}_{metric}", m[metric])
        return str(run.info.run_id)


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("train", "score"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--lines-dir", type=Path, default=LINES_DIR)
        cmd.add_argument("--labels-dir", type=Path, default=LABELS_DIR)
        cmd.add_argument("--model-dir", type=Path, default=MODEL_DIR)
        cmd.add_argument("--data-dir", type=Path, default=DATA_DIR, help="reports go to eval/")
        cmd.add_argument("--resamples", type=int, default=1000, help="bootstrap resamples")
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
    out = data_dir / "eval" / f"blunder-risk-{result['split']}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n", "utf-8")
    return out


def main(argv: Sequence[str] | None = None) -> int:
    """Run `train` or `score`.

    Returns:
        0 on success, 1 when shards or labels are missing, 2 for the test split without --final.
    """
    args = _parse_args(argv)
    if not (args.lines_dir / "validation").exists():
        print(f"error: {args.lines_dir} has no shards. Run think_lines first.", file=sys.stderr)
        return 1
    if not (args.labels_dir / "validation.parquet").exists():
        print(f"error: {args.labels_dir} has no labels. Run blunder_labels.", file=sys.stderr)
        return 1
    if args.command == "score":
        if args.split == "test" and not args.final:
            print("error: the test split is for the final number. Pass --final.", file=sys.stderr)
            return 2
        result = score(args.lines_dir, args.labels_dir, args.model_dir, args.split, args.resamples)
        path = _write_report(args.data_dir, result)
        print(_table(result))
        print(f"{result['split']}: {result['rows']:,} positions. Wrote {path}.")
        return 0

    info = train(args.lines_dir, args.labels_dir, args.model_dir, args.rounds, args.threads)
    result = score(args.lines_dir, args.labels_dir, args.model_dir, "validation", args.resamples)
    path = _write_report(args.data_dir, result)
    print(_table(result))
    print(f"Trained on {info['train_rows']:,} rows in {info['seconds']} s. Wrote {path}.")
    for name in ("lightgbm_noclock", "lightgbm"):
        m = info[name]
        print(
            f"{name}: best iteration {m['best_iteration']}. Top gain: {', '.join(m['top_gain'])}."
        )
    if not args.no_mlflow:
        dirs = {"lines_dir": str(args.lines_dir), "labels_dir": str(args.labels_dir)}
        run_id = _log_mlflow(args.mlruns_dir, {**info, **dirs}, result)
        print(f"MLflow run {run_id} (experiment blunder-risk).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
