"""LightGBM theme models: one binary model per pattern theme, on the E2a features.

Run from the repo root:

    uv run --package premove-ml python -m premove_ml.theme_lgbm train
    uv run --package premove-ml python -m premove_ml.theme_lgbm score --split validation

`train` fits the 7 pattern themes on a fixed train sample, with early stopping and a
threshold per theme on validation. `score` scores one split for the model card. The
test split needs `--final`: read it once, for the final number only.

mateIn1, mateIn2 and doubleCheck get no model. They are true by definition, and the rules
score 1.00 on them. Both methods take them from the rule flags. The script prints counts and
F1 tables only, never a puzzle row.
"""

import argparse
import json
import sys
import tempfile
import time
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb
import lightgbm as lgb
import numpy as np
import numpy.typing as npt
import pyarrow as pa

from premove_chess.themes import THEMES, Theme
from premove_ml.features import FEATURE_COLUMNS, FEATURES_VERSION
from premove_ml.paths import DATA_DIR, MLRUNS_DIR
from premove_ml.split import SPLIT_RULE_VERSION, Split
from premove_ml.theme_eval import Counts, macro_f1, micro_f1

MODEL_VERSION = "v1"
"""Bump on any change to the inputs, parameters or threshold rule."""

PATTERN_THEMES: tuple[Theme, ...] = (
    "backRankMate",
    "discoveredAttack",
    "fork",
    "pin",
    "skewer",
    "hangingPiece",
    "trappedPiece",
)
"""Themes with a model. The headline macro F1 averages these 7."""

RULE_THEMES: tuple[Theme, ...] = tuple(t for t in THEMES if t not in PATTERN_THEMES)
"""Themes true by definition. Both methods take them from the rule flags."""

THEME_SOURCES: dict[str, str] = {
    t: "lightgbm" if t in PATTERN_THEMES and t != "hangingPiece" else "rules" for t in THEMES
}
"""Served method per theme (E8, ADR 0014). The rules find hanging pieces on user positions
that LightGBM misses. LightGBM raises fewer false alarms on quiet positions for the rest."""


def served_tags(rules: frozenset[Theme], lightgbm: frozenset[Theme]) -> frozenset[Theme]:
    """Combine the two methods by `THEME_SOURCES`.

    Args:
        rules: Themes the rules name.
        lightgbm: Pattern themes the models name.
    """
    return frozenset(
        t for t in THEMES if t in (lightgbm if THEME_SOURCES[t] == "lightgbm" else rules)
    )


INPUT_COLUMNS: list[str] = [*FEATURE_COLUMNS, *(f"rule_{t}" for t in THEMES)]
"""Model inputs, in order: the 53 features, then the 10 rule flags. Nothing else.

Puzzle id, split, rating and labels never enter. The product never knows a rating.
"""

CATEGORICAL = ["move_piece"]
"""The moved piece type is a category, not a size."""

FEATURES_DIR = DATA_DIR / "features" / "theme-v1"
MODEL_DIR = DATA_DIR / "models" / f"theme-lgbm-{MODEL_VERSION}"
TRAIN_ROWS = 2_000_000
"""Default train sample. It fits the 8 GB laptop (decision 1 of the E2b plan)."""

BATCH_ROWS = 100_000
DUCKDB_MEMORY = "512MB"
"""DuckDB spills to disk past this, so loading stays inside the laptop's RAM."""
THRESHOLDS = np.round(np.arange(0.05, 0.951, 0.01), 2)
"""Candidate cuts for the per-theme threshold."""


def params(threads: int) -> dict[str, Any]:
    """Fixed LightGBM parameters. Deterministic: the same inputs give the same models."""
    return {
        "objective": "binary",
        "metric": "binary_logloss",
        "num_leaves": 63,
        "learning_rate": 0.1,
        "min_data_in_leaf": 100,
        "num_threads": threads,
        "seed": 0,
        "deterministic": True,
        "force_col_wise": True,
        "verbose": -1,
    }


@dataclass
class SplitData:
    """One split as arrays. Rows are in md5(puzzle_id) order."""

    x: npt.NDArray[np.float32]
    """Rows by `INPUT_COLUMNS`."""
    labels: dict[Theme, npt.NDArray[np.bool_]]
    """The Lichess themes."""
    rules: dict[Theme, npt.NDArray[np.bool_]]
    """The rule flags, also inside `x`."""


def load_split(features_dir: Path, split: Split, limit: int | None = None) -> SplitData:
    """Read one split of the feature shards into arrays, batch by batch.

    Args:
        features_dir: The folder with one subfolder of Parquet shards per split.
        split: The split to read. Read "test" only for the final number.
        limit: Keep the first N rows by md5 of the puzzle id. The sample never changes.

    Returns:
        Features as float32 and labels and rule flags as booleans.
    """
    source = "'" + (features_dir / split / "*.parquet").as_posix().replace("'", "''") + "'"
    inputs = ", ".join(f'CAST("{c}" AS FLOAT)' for c in INPUT_COLUMNS)
    flags = ", ".join(f'"label_{t}"' for t in THEMES)
    with tempfile.TemporaryDirectory() as spill:
        con = duckdb.connect()
        for setting in (
            "SET enable_progress_bar = false",
            f"SET memory_limit = '{DUCKDB_MEMORY}'",
            "SET threads = 2",
            f"SET temp_directory = '{Path(spill).as_posix()}'",
        ):
            con.execute(setting)
        where, params = "", []
        if limit is not None:
            # The md5 of the Nth row by md5 order. Sorting the hashes alone stays small.
            cutoff = con.execute(
                f"SELECT max(h) FROM (SELECT md5(puzzle_id) AS h FROM read_parquet({source}) "
                f"ORDER BY h LIMIT {int(limit)})"
            ).fetchall()[0][0]
            if cutoff is not None:
                where, params = "WHERE md5(puzzle_id) <= ?", [cutoff]
        source_rows = f"FROM read_parquet({source}) {where}"
        total = int(con.execute(f"SELECT count(*) {source_rows}", params).fetchall()[0][0])
        query = f"SELECT {inputs}, {flags} {source_rows} ORDER BY md5(puzzle_id)"
        try:
            return _read(con.sql(query, params=params).to_arrow_reader(BATCH_ROWS), total)
        finally:
            con.close()  # before the spill folder goes


def _read(reader: Iterable[pa.RecordBatch], total: int) -> SplitData:
    width = len(INPUT_COLUMNS)
    x = np.empty((total, width), dtype=np.float32)
    labels = {t: np.empty(total, dtype=np.bool_) for t in THEMES}
    start = 0
    for batch in reader:
        end = start + batch.num_rows
        for j in range(width):
            x[start:end, j] = batch.column(j).to_numpy(zero_copy_only=False)
        for k, theme in enumerate(THEMES):
            labels[theme][start:end] = batch.column(width + k).to_numpy(zero_copy_only=False)
        start = end
    rules = {t: x[:, INPUT_COLUMNS.index(f"rule_{t}")] > 0.5 for t in THEMES}
    return SplitData(x, labels, rules)


def best_threshold(
    probs: npt.NDArray[np.floating[Any]], labels: npt.NDArray[np.bool_]
) -> tuple[float, float]:
    """Pick the cut with the best F1. A row is positive when its probability is at least the cut.

    Ties go to the lowest cut.

    Returns:
        The cut and its F1.
    """
    best = (float(THRESHOLDS[0]), -1.0)
    for cut in THRESHOLDS:
        f1 = counts_from(probs >= cut, labels).f1
        if f1 > best[1]:
            best = (float(cut), f1)
    return best


def counts_from(pred: npt.NDArray[np.bool_], true: npt.NDArray[np.bool_]) -> Counts:
    """Count true positives, false positives and false negatives for one theme."""
    return Counts(
        tp=int(np.sum(pred & true)), fp=int(np.sum(pred & ~true)), fn=int(np.sum(~pred & true))
    )


class ThemeModels:
    """The saved pattern-theme models with their thresholds."""

    def __init__(self, boosters: Mapping[Theme, lgb.Booster], thresholds: Mapping[str, float]):
        """Hold loaded boosters and their cuts. Use `load`."""
        self.boosters = dict(boosters)
        self.thresholds = dict(thresholds)

    @classmethod
    def load(cls, model_dir: Path) -> "ThemeModels":
        """Load the models that `train` wrote to `model_dir`."""
        info = json.loads((model_dir / "model.json").read_text("utf-8"))
        if info["feature_columns"] != INPUT_COLUMNS:
            raise ValueError("the saved models use other input columns. Train again.")
        boosters = {t: lgb.Booster(model_file=str(model_dir / f"{t}.txt")) for t in PATTERN_THEMES}
        return cls(boosters, info["thresholds"])

    def predict_proba(self, x: npt.NDArray[np.float32]) -> dict[Theme, npt.NDArray[np.float64]]:
        """Probability per pattern theme, for rows in `INPUT_COLUMNS` order."""
        return {t: np.asarray(b.predict(x), dtype=np.float64) for t, b in self.boosters.items()}

    def predict(self, x: npt.NDArray[np.float32]) -> dict[Theme, npt.NDArray[np.bool_]]:
        """Yes or no per pattern theme, with the thresholds from validation."""
        return {t: p >= self.thresholds[t] for t, p in self.predict_proba(x).items()}


def train(
    features_dir: Path,
    model_dir: Path,
    *,
    train_rows: int | None = TRAIN_ROWS,
    rounds: int = 500,
    threads: int = 2,
    early_stop: int = 30,
) -> dict[str, Any]:
    """Fit one model per pattern theme and save it with its validation threshold.

    The binned train set is built once. Each theme only swaps the label.

    Args:
        features_dir: The E2a feature shards.
        model_dir: Output folder for `<theme>.txt` and `model.json`.
        train_rows: Train sample size by md5 order. None reads all of train.
        rounds: Most boosting rounds per theme.
        threads: LightGBM threads.
        early_stop: Stop after this many rounds without a better validation log loss.

    Returns:
        The content of `model.json`.
    """
    started = time.perf_counter()
    data = load_split(features_dir, "train", train_rows)
    valid = load_split(features_dir, "validation")
    n_train = int(data.x.shape[0])
    p = params(threads)
    first = PATTERN_THEMES[0]
    dtrain = lgb.Dataset(
        data.x,
        label=data.labels[first].astype(np.float32),
        feature_name=INPUT_COLUMNS,
        categorical_feature=CATEGORICAL,
        params=p,
        free_raw_data=True,
    ).construct()
    dvalid = lgb.Dataset(
        valid.x,
        label=valid.labels[first].astype(np.float32),
        feature_name=INPUT_COLUMNS,
        categorical_feature=CATEGORICAL,
        reference=dtrain,
        params=p,
    ).construct()
    labels = data.labels
    del data  # the binned set holds what training needs

    model_dir.mkdir(parents=True, exist_ok=True)
    thresholds: dict[str, float] = {}
    best_rounds: dict[str, int] = {}
    valid_f1: dict[str, float] = {}
    for theme in PATTERN_THEMES:
        dtrain.set_label(labels[theme].astype(np.float32))
        dvalid.set_label(valid.labels[theme].astype(np.float32))
        booster = lgb.train(
            p,
            dtrain,
            num_boost_round=rounds,
            valid_sets=[dvalid],
            callbacks=[lgb.early_stopping(early_stop, verbose=False)],
        )
        probs = np.asarray(booster.predict(valid.x, num_iteration=booster.best_iteration))
        thresholds[theme], valid_f1[theme] = best_threshold(probs, valid.labels[theme])
        best_rounds[theme] = int(booster.best_iteration)
        booster.save_model(str(model_dir / f"{theme}.txt"), num_iteration=booster.best_iteration)
        print(f"{theme}: {best_rounds[theme]} rounds, cut {thresholds[theme]:.2f}")

    info: dict[str, Any] = {
        "model_version": MODEL_VERSION,
        "features_version": FEATURES_VERSION,
        "split_rule": SPLIT_RULE_VERSION,
        "lightgbm_version": lgb.__version__,
        "params": p,
        "max_rounds": rounds,
        "early_stop": early_stop,
        "train_rows": n_train,
        "validation_rows": int(valid.x.shape[0]),
        "feature_columns": INPUT_COLUMNS,
        "categorical": CATEGORICAL,
        "thresholds": thresholds,
        "rounds": best_rounds,
        "validation_f1": valid_f1,
        "seconds": round(time.perf_counter() - started, 1),
    }
    (model_dir / "model.json").write_text(json.dumps(info, indent=2) + "\n", "utf-8")
    return info


def _method(pred: Mapping[Theme, npt.NDArray[np.bool_]], data: SplitData) -> dict[str, Any]:
    counts = {t: counts_from(pred[t], data.labels[t]) for t in THEMES}
    return {
        "macro_f1_7": macro_f1({t: counts[t] for t in PATTERN_THEMES}),
        "macro_f1_10": macro_f1(counts),
        "micro_f1_10": micro_f1(counts),
        "themes": {
            t: {
                "tp": c.tp,
                "fp": c.fp,
                "fn": c.fn,
                "support": c.support,
                "precision": c.precision,
                "recall": c.recall,
                "f1": c.f1,
            }
            for t, c in counts.items()
        },
    }


def score(features_dir: Path, model_dir: Path, split: Split) -> dict[str, Any]:
    """Score LightGBM and the rule flags on one split.

    Returns:
        The report: both methods with per-theme counts and the macro and micro F1.
    """
    data = load_split(features_dir, split)
    models = ThemeModels.load(model_dir)
    info = json.loads((model_dir / "model.json").read_text("utf-8"))
    lgbm = {**data.rules, **models.predict(data.x)}
    return {
        "split": split,
        "rows": int(data.x.shape[0]),
        "model_version": info["model_version"],
        "lightgbm_version": info["lightgbm_version"],
        "features_version": info["features_version"],
        "lightgbm": _method(lgbm, data),
        "rules": _method(data.rules, data),
    }


def _table(report: Mapping[str, Any]) -> str:
    lines = ["| Theme | Support | Rules F1 | LightGBM P | LightGBM R | LightGBM F1 |"]
    lines.append("|---|---|---|---|---|---|")
    for t in THEMES:
        r, m = report["rules"]["themes"][t], report["lightgbm"]["themes"][t]
        lines.append(
            f"| {t} | {m['support']:,} | {r['f1']:.2f} | {m['precision']:.2f} "
            f"| {m['recall']:.2f} | {m['f1']:.2f} |"
        )
    for key, name in (("macro_f1_7", "macro F1, 7"), ("macro_f1_10", "macro F1, 10")):
        lines.append(
            f"| {name} | | {report['rules'][key]:.3f} | | | {report['lightgbm'][key]:.3f} |"
        )
    lines.append(
        f"| micro F1, 10 | | {report['rules']['micro_f1_10']:.3f} | | "
        f"| {report['lightgbm']['micro_f1_10']:.3f} |"
    )
    return "\n".join(lines)


def _log_mlflow(mlruns_dir: Path, info: Mapping[str, Any], report: Mapping[str, Any]) -> str:
    import mlflow

    from premove_ml.tracking import git_commit, start_run

    with start_run("theme-lgbm", mlruns_dir) as run:
        mlflow.log_params(
            {
                "model_version": info["model_version"],
                "features_version": info["features_version"],
                "split_rule": info["split_rule"],
                "lightgbm_version": info["lightgbm_version"],
                "train_rows": info["train_rows"],
                "max_rounds": info["max_rounds"],
                "early_stop": info["early_stop"],
                "git_commit": git_commit(),
                **{f"param_{k}": v for k, v in info["params"].items()},
            }
        )
        metrics: dict[str, float] = {"seconds": info["seconds"]}
        for method in ("lightgbm", "rules"):
            for key in ("macro_f1_7", "macro_f1_10", "micro_f1_10"):
                metrics[f"{method}_{key}"] = report[method][key]
        for t in PATTERN_THEMES:
            metrics[f"{t}_f1"] = report["lightgbm"]["themes"][t]["f1"]
            metrics[f"{t}_threshold"] = info["thresholds"][t]
            metrics[f"{t}_rounds"] = info["rounds"][t]
        mlflow.log_metrics(metrics)
        mlflow.log_artifacts(str(Path(info["model_dir"])), "model")
        return str(run.info.run_id)


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("train", "score"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--features-dir", type=Path, default=FEATURES_DIR)
        cmd.add_argument("--model-dir", type=Path, default=MODEL_DIR)
        cmd.add_argument("--data-dir", type=Path, default=DATA_DIR, help="reports go to eval/")
    train_cmd = sub.choices["train"]
    train_cmd.add_argument("--train-rows", type=int, default=TRAIN_ROWS)
    train_cmd.add_argument("--rounds", type=int, default=500)
    train_cmd.add_argument("--threads", type=int, default=2)
    train_cmd.add_argument("--mlruns-dir", type=Path, default=MLRUNS_DIR)
    train_cmd.add_argument("--no-mlflow", action="store_true")
    score_cmd = sub.choices["score"]
    score_cmd.add_argument("--split", default="validation", choices=["validation", "test"])
    score_cmd.add_argument("--final", action="store_true", help="allow the test split")
    return parser.parse_args(argv)


def _write_report(data_dir: Path, report: Mapping[str, Any]) -> Path:
    out = data_dir / "eval" / f"theme-lgbm-{report['split']}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", "utf-8")
    return out


def main(argv: Sequence[str] | None = None) -> int:
    """Run `train` or `score`.

    Returns:
        0 on success, 1 when the features are missing, 2 for the test split without --final.
    """
    args = _parse_args(argv)
    if not (args.features_dir / "validation").exists():
        print(f"error: {args.features_dir} has no shards. Run E2a first.", file=sys.stderr)
        return 1
    if args.command == "score":
        if args.split == "test" and not args.final:
            print("error: the test split is for the final number. Pass --final.", file=sys.stderr)
            return 2
        report = score(args.features_dir, args.model_dir, args.split)
        path = _write_report(args.data_dir, report)
        print(_table(report))
        print(f"{report['split']}: {report['rows']:,} puzzles. Wrote {path}.")
        return 0

    info = train(
        args.features_dir,
        args.model_dir,
        train_rows=args.train_rows,
        rounds=args.rounds,
        threads=args.threads,
    )
    report = score(args.features_dir, args.model_dir, "validation")
    path = _write_report(args.data_dir, report)
    print(_table(report))
    print(f"Trained on {info['train_rows']:,} rows in {info['seconds']} s. Wrote {path}.")
    if not args.no_mlflow:
        run_id = _log_mlflow(args.mlruns_dir, {**info, "model_dir": str(args.model_dir)}, report)
        print(f"MLflow run {run_id} (experiment theme-lgbm).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
