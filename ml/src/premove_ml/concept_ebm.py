"""Concept EBM: what each concept change costs in win chance, learned from the engine (c11).

Fits an Explainable Boosting Machine on the rows from `concept_rows`. The target is the mover's
win-chance gap, clipped to 0 to 100. The model is a sum of one table per input plus at most 10
tables for pairs, so each input's share of a prediction is one table read. `terms.json` holds
the tables, and `predict` scores them with numpy alone.

Gate 1: on held-out quiet rows the model explains at least 0.05 more variance than an EBM on
pieces, phase and `see`. LightGBM on the same inputs is reported next to it.

`interpret-core` is installed on Kaggle only (`kaggle_run`, job `ebm`).

Usage:
    uv run --package premove-ml python -m premove_ml.kaggle_run push --job ebm --user <name>
"""

import argparse
import importlib
import json
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import lightgbm as lgb
import numpy as np
import pyarrow.parquet as pq

from premove_chess.concept_delta import CONCEPT_INPUTS, INPUTS
from premove_ml.paths import DATA_DIR, MLRUNS_DIR

VERSION = "v1"
ROWS_FILE = "rows.parquet"
BASELINE = ("see", "pieces", "phase")
PAIRS, SEED, GATE = 10, 11, 0.05
MATCH = 1e-6
"""Largest allowed difference between the exported tables and the fitted model."""
type Terms = dict[str, Any]


def load(path: Path, split: str, limit: int | None = None) -> dict[str, np.ndarray]:
    """One split as arrays: `x` in `INPUTS` order, `y` clipped to 0 to 100, and `quiet`."""
    table = pq.read_table(path, columns=[*INPUTS, "gap", "quiet"], filters=[("split", "=", split)])
    if limit is not None:  # quiet rows come first in the file, so take an even spread
        table = table.take(np.linspace(0, len(table) - 1, min(limit, len(table)), dtype=int))
    x = np.column_stack([table[c].to_numpy().astype(float) for c in INPUTS])
    y = np.clip(table["gap"].to_numpy().astype(float), 0, 100)
    return {"x": x, "y": y, "quiet": table["quiet"].to_numpy().astype(bool)}


def r_squared(y: np.ndarray, p: np.ndarray) -> float:
    """Share of the variance of `y` that `p` explains."""
    return float(1 - np.sum((y - p) ** 2) / np.sum((y - y.mean()) ** 2))


def fit_ebm(x: np.ndarray, y: np.ndarray, names: Sequence[str], pairs: int, workers: int) -> Any:
    """Fit one EBM. Needs `interpret-core`, which only the Kaggle job installs."""
    glassbox = importlib.import_module("interpret.glassbox")
    model = glassbox.ExplainableBoostingRegressor(
        feature_names=list(names),
        feature_types=["continuous"] * len(names),
        interactions=pairs,
        random_state=SEED,
        n_jobs=workers,
    )
    return model.fit(x, y)


def fit_lightgbm(x: np.ndarray, y: np.ndarray, workers: int) -> lgb.Booster:
    """The challenger: boosted trees on the same rows."""
    params = {"objective": "regression", "learning_rate": 0.05, "num_leaves": 31, "verbose": -1}
    params |= {"seed": SEED, "deterministic": True, "num_threads": workers}
    return lgb.train(params, lgb.Dataset(x, y), num_boost_round=500)


def export_terms(model: Any, names: Sequence[str]) -> Terms:
    """The fitted tables as plain lists: the intercept, then inputs, bin edges and scores.

    The library keeps a bin for missing values first and one for unseen values last on each
    axis. These inputs have neither, so both are dropped.
    """
    terms = []
    for features, scores in zip(model.term_features_, model.term_scores_, strict=True):
        edges = []
        for f in features:
            levels = model.bins_[f]  # one set of edges for single terms, coarser ones for pairs
            edges.append([float(e) for e in levels[min(len(levels), len(features)) - 1]])
        inner = np.asarray(scores)[tuple(slice(1, -1) for _ in features)]
        terms.append(
            {"inputs": [names[f] for f in features], "edges": edges, "scores": inner.tolist()}
        )
    return {"intercept": float(np.ravel(model.intercept_)[0]), "terms": terms}


def term_values(model: Terms, x: np.ndarray, names: Sequence[str]) -> np.ndarray:
    """Each term's points for each row: rows by terms. A value on an edge goes to the upper bin."""
    at = {name: i for i, name in enumerate(names)}
    out = np.empty((len(x), len(model["terms"])))
    for i, term in enumerate(model["terms"]):
        bins = tuple(
            np.digitize(x[:, at[name]], edges)
            for name, edges in zip(term["inputs"], term["edges"], strict=True)
        )
        out[:, i] = np.asarray(term["scores"])[bins]
    return out


def predict(model: Terms, x: np.ndarray, names: Sequence[str]) -> np.ndarray:
    """The predicted gap: the intercept plus every term."""
    return np.asarray(model["intercept"] + term_values(model, x, names).sum(axis=1))


def concept_share(model: Terms, x: np.ndarray, names: Sequence[str]) -> float:
    """Share of the summed absolute term points that comes from terms with a concept input."""
    size = np.abs(term_values(model, x, names)).mean(axis=0)
    concept = [any(n in CONCEPT_INPUTS for n in t["inputs"]) for t in model["terms"]]
    return float(size[np.array(concept)].sum() / size.sum())


def gate_one(full: float, base: float) -> dict[str, Any]:
    """Gate 1 on the two R squared values from quiet test rows."""
    margin = full - base
    return {"margin": round(margin, 4), "bar": GATE, "pass": bool(margin >= GATE)}


def run(rows: Path, out_dir: Path, workers: int, limit: int | None, commit: str) -> dict[str, Any]:
    """Fit the model, its baseline and LightGBM on train, score test, write terms and report."""
    started = time.monotonic()
    folder = out_dir / (f"concept-ebm-{VERSION}" + ("" if limit is None else "-sample"))
    folder.mkdir(parents=True, exist_ok=True)
    train, test = load(rows, "train", limit), load(rows, "test", limit)
    models, p, matches = {}, {}, {}
    for key, names, pairs in (("ebm", INPUTS, PAIRS), ("baseline", BASELINE, PAIRS)):
        cols = [INPUTS.index(n) for n in names]
        fitted = fit_ebm(train["x"][:, cols], train["y"], names, pairs, workers)
        models[key] = export_terms(fitted, names)
        p[key] = predict(models[key], test["x"][:, cols], names)
        matches[key] = float(np.abs(p[key] - fitted.predict(test["x"][:, cols])).max())
        if matches[key] > MATCH:
            raise ValueError(f"{key}: the exported tables differ by {matches[key]}.")
        print(f"fitted {key}, {time.monotonic() - started:.0f} s", flush=True)
    booster = fit_lightgbm(train["x"], train["y"], workers)
    p["lightgbm"] = np.asarray(booster.predict(test["x"]))
    q = test["quiet"]
    quiet = {k: round(r_squared(test["y"][q], v[q]), 4) for k, v in p.items()}
    terms = models["ebm"]["terms"]
    report = {
        "version": VERSION,
        "commit": commit,
        "limit": limit,
        "counts": {
            "train": len(train["y"]),
            "train_quiet": int(train["quiet"].sum()),
            "test": len(test["y"]),
            "test_quiet": int(q.sum()),
            "pairs": sum(len(t["inputs"]) == 2 for t in terms),
        },
        "r2_quiet": quiet,
        "r2_all": {k: round(r_squared(test["y"], v), 4) for k, v in p.items()},
        "concept_share_quiet": round(concept_share(models["ebm"], test["x"][q], INPUTS), 4),
        "largest_export_difference": matches,
        "gate_1": gate_one(
            r_squared(test["y"][q], p["ebm"][q]), r_squared(test["y"][q], p["baseline"][q])
        ),
        "wall_s": round(time.monotonic() - started, 1),
    }
    (folder / "terms.json").write_text(json.dumps(models["ebm"]), "utf-8", newline="\n")
    (folder / "manifest.json").write_text(json.dumps(report, indent=1), "utf-8", newline="\n")
    return report


def log_manifest(manifest: Mapping[str, Any], mlruns_dir: Path) -> None:
    """Log one MLflow run in the `concept-ebm` experiment from a finished manifest."""
    import mlflow

    from premove_ml.tracking import start_run

    with start_run("concept-ebm", mlruns_dir):
        mlflow.log_params({"version": manifest["version"], "commit": manifest["commit"]})
        mlflow.log_metrics({f"r2_quiet_{k}": v for k, v in manifest["r2_quiet"].items()})
        mlflow.log_metric("gate_1_margin", manifest["gate_1"]["margin"])


def main(argv: Sequence[str] | None = None) -> int:
    """Fit, score and export. Runs as the Kaggle job `ebm`."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--rows", type=Path, required=True, help="rows.parquet of concept_rows")
    parser.add_argument("--out-dir", type=Path, default=DATA_DIR / "concept")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--limit", type=int, help="rows per split")
    parser.add_argument("--commit", required=True, help="code commit (the Kaggle kernel passes it)")
    parser.add_argument("--no-mlflow", action="store_true", help="skip the MLflow run")
    args = parser.parse_args(argv)
    report = run(args.rows, args.out_dir, args.workers, args.limit, args.commit)
    if not args.no_mlflow:
        log_manifest(report, MLRUNS_DIR)
    print(json.dumps({k: report[k] for k in ("counts", "r2_quiet", "r2_all", "gate_1")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
