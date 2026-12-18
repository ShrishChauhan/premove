"""Name the positional idea behind a slow slide with the slide EBM (research c11 round 2).

`--fit` trains the EBM on the windows of `slide_model` and writes its tables. It runs as the
Kaggle job `slides`, which installs `interpret-core`. Without it, the tables price each change in
the slides of `slide_audit`, and the most costly change becomes the slide's name. See
`plans/c11b-slide-combiner.md`, gate 2.

Usage:
    uv run --package premove-ml python -m premove_ml.slide_names --terms <terms.json> \
        --slides <slide-names-v1/rows.json> --train <train-200000.parquet>
"""

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow.parquet as pq

from premove_chess.concept_delta import CONCEPT_INPUTS
from premove_chess.slides import OwnMove
from premove_ml import concept_ebm, slide_model
from premove_ml.paths import DATA_DIR, MLRUNS_DIR
from premove_ml.slide_model import ALL_INPUTS as INPUTS

VERSION = "v2"
"""v2 adds the plan terms (c11c)."""
TRAIN_FILE, TEST_FILE = "train-200000.parquet", "test-40000.parquet"
LEAST = 0.5
"""Win-chance points a change must cost to become the name."""
NEVER_NAMED = ("hole_own", "hole_opp")
"""Their sign is wrong in the fit."""
GROUPS = {
    "development": ("undeveloped",),
    "centre and space": ("centre_pawns", "centre_control", "space"),
    "king safety": ("shelter", "king_files", "castling"),
}
"""Plan terms that make one idea. Both sides count together, because each idea is a race."""
IDEAS = {n: (n,) for n in CONCEPT_INPUTS} | {
    idea: tuple(f"{t}_{side}" for t in parts for side in ("own", "opp"))
    for idea, parts in GROUPS.items()
}


def fit(train: Path, test: Path, out_dir: Path, workers: int, commit: str) -> dict[str, Any]:
    """Fit the EBM, check its exported tables and score held-out windows."""
    folder = out_dir / f"slide-ebm-{VERSION}"
    folder.mkdir(parents=True, exist_ok=True)
    x, y = slide_model._xy(pq.read_table(train), INPUTS)
    held, truth = slide_model._xy(pq.read_table(test), INPUTS)
    model = concept_ebm.fit_ebm(x, y, INPUTS, concept_ebm.PAIRS, workers)
    terms = concept_ebm.export_terms(model, INPUTS)
    predicted = concept_ebm.predict(terms, held, INPUTS)
    if (gap := float(np.abs(predicted - model.predict(held)).max())) > concept_ebm.MATCH:
        raise ValueError(f"The exported tables differ by {gap}.")
    report = {
        "version": VERSION,
        "commit": commit,
        "rows": {"train": len(y), "test": len(truth)},
        "r2": round(concept_ebm.r_squared(truth, predicted), 4),
    }
    (folder / "terms.json").write_text(json.dumps(terms), "utf-8", newline="\n")
    (folder / "manifest.json").write_text(json.dumps(report, indent=1), "utf-8", newline="\n")
    return report


def log_manifest(manifest: Mapping[str, Any], mlruns_dir: Path) -> None:
    """Log one MLflow run in the `slide-ebm` experiment from a finished manifest."""
    import mlflow

    from premove_ml.tracking import start_run

    with start_run("slide-ebm", mlruns_dir):
        mlflow.log_params({"version": manifest["version"], "commit": manifest["commit"]})
        mlflow.log_metric("r2", manifest["r2"])


def costs(terms: concept_ebm.Terms, row: Mapping[str, float]) -> dict[str, float]:
    """The points each changed idea costs the mover, most costly first."""
    changed = {idea: ns for idea, ns in IDEAS.items() if any(row[n] != 0 for n in ns)}
    x = np.array([[row[n] for n in INPUTS]] * (len(changed) + 1))
    for i, names in enumerate(changed.values(), 1):
        x[i, [INPUTS.index(n) for n in names]] = 0
    full, *rest = concept_ebm.predict(terms, x, INPUTS)
    out = {idea: round(float(full - r), 2) for idea, r in zip(changed, rest, strict=True)}
    return dict(sorted(out.items(), key=lambda kv: (-kv[1], kv[0])))


def name(found: Mapping[str, float]) -> str | None:
    """The most costly idea, or None when none costs `LEAST` points."""
    for idea, points in found.items():
        if idea not in NEVER_NAMED:
            return idea if points >= LEAST else None
    return None


def slide_row(slide: Mapping[str, Any]) -> dict[str, float]:
    """The model inputs of one `slide_audit` row."""
    length = (slide["last_ply"] - slide["first_ply"]) // 2 + 1
    start = OwnMove(slide["first_ply"], slide["start_fen"], slide["dump_start"], 0.0)
    end = OwnMove(slide["last_ply"] + 2, slide["end_fen"], slide["dump_end"], 0.0)
    return slide_model.window_row([start, end], 0, 1) | {"length": float(length)}


def main(argv: Sequence[str] | None = None) -> int:
    """Fit on Kaggle (`--fit`), or name the slides of one audit file."""
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--fit", action="store_true", help="train the EBM (Kaggle job `slides`)")
    p.add_argument("--train", type=Path, required=True, help="training windows")
    p.add_argument("--test", type=Path, help="held-out windows (fit)")
    p.add_argument("--out-dir", type=Path, default=DATA_DIR / "concept")
    p.add_argument("--workers", type=int, default=2)
    p.add_argument("--commit", default="", help="code commit (the Kaggle kernel passes it)")
    p.add_argument("--no-mlflow", action="store_true", help="skip the MLflow run")
    p.add_argument("--terms", type=Path, help="terms.json of the fit")
    p.add_argument("--slides", type=Path, help="rows.json of slide_audit")
    args = p.parse_args(argv)
    if args.fit:
        report = fit(args.train, args.test, args.out_dir, args.workers, args.commit)
        if not args.no_mlflow:
            log_manifest(report, MLRUNS_DIR)
        print(json.dumps(report))
        return 0
    if not args.terms or not args.slides:
        print("error: naming needs --terms and --slides.", file=sys.stderr)
        return 1
    terms = json.loads(args.terms.read_text("utf-8"))
    used = set(pq.read_table(args.train, columns=["game_id"])["game_id"].to_pylist())
    out = []
    for i, slide in enumerate(json.loads(args.slides.read_text("utf-8")), 1):
        if slide["game_id"] in used:
            print(f"slide {i}: skipped, its game is in the training windows")
            continue
        found = costs(terms, slide_row(slide))
        out.append({"slide": i, "name": name(found), "costs": found})
    path = args.slides.with_name("names.json")
    path.write_text(json.dumps(out, indent=1), "utf-8", newline="\n")
    print(f"named {sum(r['name'] is not None for r in out)} of {len(out)} slides in {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
