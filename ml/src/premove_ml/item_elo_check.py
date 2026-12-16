"""G8 offline check: the product's item Elo rule reproduces H1a on H1 data.

The API rates attempts with `premove_chess.item_elo.update`. This replays H1's implicit
attempts through that same function. Each attempt's item is H1a's rating prior turned into
Elo points, with item step 0, since H1 has no item term. The user starts at offset 0. The
November scores must match H1a's single-concept Elo.

Usage:
    uv run --package premove-ml python -m premove_ml.item_elo_check
"""

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

import numpy as np

from premove_chess.item_elo import LOGIT_POINTS, Rating, expected, update
from premove_ml.blunder_risk import auc, log_loss
from premove_ml.learner_models import Attempts, calibration_error, load, rating_logits
from premove_ml.paths import DATA_DIR

VERSION = "v1"
OUT_DIR = DATA_DIR / "learner"

H1 = {"auc": 0.6551, "calibration_error": 0.41}
"""H1a's single-concept Elo on November (`ml/model-cards/learner-models.md`)."""

AUC_TOLERANCE, CALIBRATION_TOLERANCE = 0.001, 0.1


def replay(a: Attempts, prior: np.ndarray) -> np.ndarray:
    """The product rule's prediction for each attempt, made before its update.

    Args:
        a: Attempts in time order.
        prior: H1a's rating logit per row. The item sits that many logits below the user.
    """
    users: dict[int, Rating] = {}
    out = np.empty(len(prior))
    for i, (player, found) in enumerate(zip(a.player, a.found, strict=True)):
        user = users.get(int(player), Rating(0.0))
        item = Rating(-float(prior[i]) * LOGIT_POINTS)
        out[i] = expected(user.value, item.value)
        users[int(player)], _ = update(user, item, bool(found), k_item=0)
    return out


def score(a: Attempts, p: np.ndarray) -> dict[str, float]:
    """AUC, log loss and calibration error on the test rows."""
    y, q = a.found[a.test], p[a.test]
    return {
        "auc": round(auc(y, q), 4),
        "log_loss": round(log_loss(y, q), 4),
        "calibration_error": round(calibration_error(y, q), 2),
    }


def matches(row: Mapping[str, float]) -> bool:
    """True when AUC and calibration error sit within the tolerances of H1a."""
    return (
        abs(row["auc"] - H1["auc"]) <= AUC_TOLERANCE
        and abs(row["calibration_error"] - H1["calibration_error"]) <= CALIBRATION_TOLERANCE
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Run the check and write the report. Returns 0 on a match, else 1."""
    p = argparse.ArgumentParser(
        prog="premove_ml.item_elo_check", description=__doc__.split("\n")[0]
    )
    p.add_argument("--attempts-dir", type=Path, default=DATA_DIR / "attempts" / "attempts-v1")
    args = p.parse_args(argv)
    a, _ = load(args.attempts_dir)
    row = score(a, replay(a, rating_logits(a, ~a.test)))
    report = {"version": VERSION, "h1": H1, "product_rule": row, "match": matches(row)}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"item-elo-check-{VERSION}.json"
    path.write_text(json.dumps(report, indent=2) + "\n", "utf-8", newline="\n")
    print(json.dumps(report))
    return 0 if report["match"] else 1


if __name__ == "__main__":
    sys.exit(main())
