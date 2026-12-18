"""Gate 2 of the concept EBM: do its terms separate findings that matter from those that do not?

Each labelled finding gets one score. The engine's best move is compared with the nearest legal
move that leaves the finding in another state. The score is what the finding's own inputs add to
the predicted win-chance gap between the two moves. It is positive when the finding is worth
points to the side that gains from it, and 0 when no legal move changes the finding.

Labels: Shrish's G5d labels and Claude's round 2 labels, square and file kinds. Gate: AUC 0.85
or more, and 0.05 or more over piece count, on both. LightGBM contributions are the challenger.

Usage:
    uv run --package premove-ml python -m premove_ml.concept_ebm_labels \
        --terms <concept-ebm-v1/terms.json> --rows <concept-rows-v1/rows.parquet>
"""

import argparse
import json
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import chess
import lightgbm as lgb
import numpy as np

from premove_chess import slides
from premove_chess.concept_delta import CONCEPT_INPUTS, INPUTS, delta_row
from premove_ml import concept_ebm
from premove_ml.audit_ui import fen_of
from premove_ml.concept_relevance import Finding, auc, labelled, parse_claim
from premove_ml.concept_use import beneficiary
from premove_ml.label_round_use import LINES, REVIEW, engine_lines
from premove_ml.label_rounds import SQUARE_FILE, _write_json
from premove_ml.paths import DATA_DIR
from premove_ml.sts_agreement import _read_csv
from premove_ml.think_lines import ENGINE_JS, open_engine

GATE_AUC, GATE_MARGIN, CHALLENGER = 0.85, 0.05, 0.03
STATES = {"outpost": ("outpost", "outpost_held")}
"""Kinds that are one finding in different states. Other kinds have one."""
type Scorer = Callable[[np.ndarray, Sequence[int]], float]
"""The points that the inputs at some columns add to one row's prediction."""


def state(board: chess.Board, f: Finding) -> int:
    """0 when the finding is absent, 1 when it stands, 2 for a piece on the outpost."""
    found = slides.findings(board)
    kinds = STATES.get(f.kind, (f.kind,))
    held = [i for i, k in enumerate(kinds, 1) if slides.Finding(k, f.color, f.where) in found]
    return max(held, default=0)


def _after(board: chess.Board, uci: str) -> chess.Board:
    out = board.copy(stack=False)
    out.push_uci(uci)
    return out


def contrast(board: chess.Board, best: str, f: Finding) -> tuple[str, dict[str, float], int] | None:
    """The legal move nearest to `best` that leaves `f` in another state.

    Nearest is the smallest summed concept change, ties by UCI. Returns the move, its row
    against `best`, and 1 when the finding is stronger after it or -1 when weaker.
    """
    base = state(_after(board, best), f)
    options = []
    for uci in (m.uci() for m in board.legal_moves):
        change = state(_after(board, uci), f) - base
        if change:
            row = delta_row(board.fen(), uci, best)
            options.append((sum(abs(row[k]) for k in CONCEPT_INPUTS), uci, row, change))
    if not options:
        return None
    _, uci, row, change = min(options, key=lambda o: o[:2])
    return uci, row, 1 if change > 0 else -1


def finding_score(board: chess.Board, best: str, f: Finding, scorer: Scorer) -> float:
    """What `f` is worth in win-chance points to the side that gains from it."""
    found = contrast(board, best, f)
    if found is None:
        return 0.0
    _, row, change = found
    side = "own" if f.color == board.turn else "opp"
    columns = [INPUTS.index(f"{k}_{side}") for k in STATES.get(f.kind, (f.kind,))]
    loss = scorer(np.array([[row[k] for k in INPUTS]]), columns)
    gains = beneficiary(f)
    mover_gains = (f.color if gains is None else gains) == board.turn
    # A stronger finding after the other move should cut the mover's loss when the mover gains.
    return float(loss * (-change if mover_gains else change))


def ebm_scorer(terms: concept_ebm.Terms) -> Scorer:
    """The row's prediction minus the prediction with the columns at 0, pairs included."""

    def score(x: np.ndarray, columns: Sequence[int]) -> float:
        without = x.copy()
        without[:, list(columns)] = 0
        full, rest = (concept_ebm.predict(terms, v, INPUTS)[0] for v in (x, without))
        return float(full - rest)

    return score


def lightgbm_scorer(booster: lgb.Booster) -> Scorer:
    """LightGBM's own per-row contributions, summed over the columns."""

    def score(x: np.ndarray, columns: Sequence[int]) -> float:
        parts = np.asarray(booster.predict(x, pred_contrib=True))
        return float(parts[0, list(columns)].sum())

    return score


def label_rows(audit: Path, folder: Path) -> list[dict[str, Any]]:
    """The labelled square and file findings of both sources."""
    rows = [
        {"source": "g5d", "fen": fen, "finding": i["finding"], "meaningful": i["meaningful"]}
        for fen, items in labelled(audit).items()
        for i in items
        if i["kind"] in SQUARE_FILE
    ]
    review = json.loads((folder / REVIEW).read_text("utf-8"))
    for r in _read_csv(folder / "labels.csv"):
        if r["kind"] in SQUARE_FILE and r["id"] in review:
            fen = fen_of(r["analysis_url"])
            f = parse_claim(chess.Board(fen), r["kind"], r["claim"])
            meaningful = r["meaning"] == "meaningful"
            rows.append({"source": "round2", "fen": fen, "finding": f, "meaningful": meaningful})
    return rows


def summarize(rows: Sequence[Mapping[str, Any]], arms: Sequence[str]) -> dict[str, Any]:
    """AUC per source and arm, piece count next to them, and the gate."""
    out: dict[str, Any] = {}
    for source in ("g5d", "round2"):
        part = [r for r in rows if r["source"] == source]
        values = {
            arm: round(
                auc(
                    [r[arm] for r in part if r["meaningful"]],
                    [r[arm] for r in part if not r["meaningful"]],
                ),
                3,
            )
            for arm in (*arms, "pieces")
        }
        out[source] = {
            "meaningful": sum(bool(r["meaningful"]) for r in part),
            "not_meaningful": sum(not r["meaningful"] for r in part),
            "no_move_changes_it": sum(not r["changes"] for r in part),
            "auc": values,
            "pass": {
                a: values[a] >= GATE_AUC and values[a] - values["pieces"] >= GATE_MARGIN
                for a in arms
            },
        }
    both = [out["g5d"], out["round2"]]
    return out | {
        "gate_2": all(s["pass"]["ebm"] for s in both),
        "challenger_wins": all(s["auc"]["lightgbm"] - s["auc"]["ebm"] >= CHALLENGER for s in both),
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Score every labelled finding with both models and print the gate."""
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--terms", type=Path, required=True, help="terms.json of the ebm job")
    p.add_argument("--rows", type=Path, required=True, help="rows.parquet of concept_rows")
    p.add_argument("--audit", type=Path, default=DATA_DIR / "sts" / "label-audit-v1")
    p.add_argument("--round", type=Path, default=DATA_DIR / "label-round-2")
    p.add_argument("--engine", type=Path, default=ENGINE_JS, help="stockfish-19-lite-single.js")
    p.add_argument("--out", type=Path, default=DATA_DIR / "concept" / "ebm-labels-v1")
    args = p.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    rows = label_rows(args.audit, args.round)
    cache = args.out / "g5d-lines.json"
    lines = json.loads((args.round / LINES).read_text("utf-8"))
    lines |= json.loads(cache.read_text("utf-8")) if cache.exists() else {}
    missing = sorted({r["fen"] for r in rows} - set(lines))
    if missing:
        fresh = engine_lines(missing, lambda: open_engine("node", args.engine), 2)
        _write_json(cache, fresh)
        lines |= fresh
    train = concept_ebm.load(args.rows, "train")
    booster = concept_ebm.fit_lightgbm(train["x"], train["y"], 2)
    terms = json.loads(args.terms.read_text("utf-8"))
    scorers = {"ebm": ebm_scorer(terms), "lightgbm": lightgbm_scorer(booster)}
    for r in rows:
        board, best = chess.Board(r["fen"]), lines[r["fen"]][0][0]
        r["pieces"] = len(board.piece_map())
        r["changes"] = contrast(board, best, r["finding"]) is not None
        r |= {a: finding_score(board, best, r["finding"], s) for a, s in scorers.items()}
    result = summarize(rows, list(scorers))
    _write_json(args.out / "summary.json", result)
    print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
