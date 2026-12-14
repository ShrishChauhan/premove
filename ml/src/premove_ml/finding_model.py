"""Finding model: p(meaningful) for a concept finding from the signals that failed alone (G5m).

Plan: `plans/g5m-combiner.md`, PR 1 of `plans/research-c5-explanation-combiner.md`.
Features: the G5j use score, plain and safe reach, the G5i arrival test, piece counts, the
center rule and the kind. Logistic regression with L2 and Platt scaling, 5 folds grouped by
position, on Shrish's G5d labels and Claude's round 2 labels. LightGBM is the challenger.

Usage:
    uv run --package premove-ml python -m premove_ml.finding_model --audit <label-audit-v1> \
        --round <label-round-2> --engine <node_modules/stockfish/bin/stockfish-19-lite-single.js>
"""

import argparse
import csv
import json
import random
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import chess
import lightgbm as lgb
import numpy as np

from premove_chess import concepts
from premove_ml.audit_ui import fen_of
from premove_ml.concept_relevance import Finding, auc, labelled, parse_claim, threshold
from premove_ml.concept_use import beneficiary, center, use_score
from premove_ml.label_round_use import engine_lines
from premove_ml.label_rounds import SQUARE_FILE, _write_json
from premove_ml.paths import DATA_DIR
from premove_ml.safe_reach_check import _reach, route
from premove_ml.think_lines import ENGINE_JS, engine_info, open_engine

OUT_DIR = DATA_DIR / "combiner-v1"
SIGNALS = ("use", "used", "reach", "safe_reach", "see_arrival", "pieces", "phase", "center")
KINDS = ("outpost", "open_file", "half_open_file")
FEATURES = (*SIGNALS, *(f"kind_{k}" for k in KINDS))
FOLDS, SEED, L2 = 5, 5, 1.0
NONE = concepts.REACH_CAP + 1
GATE_AUC, GATE_MARGIN, GATE_REMOVED, LEAK, CHALLENGER = 0.80, 0.05, 0.40, 0.05, 0.03
SLOPE = (0.8, 1.2)
Rows = list[dict[str, Any]]


def _arrival(board: chess.Board, f: Finding) -> tuple[int, int, int]:
    """Plain reach, safe reach and the arrival test of the nearest piece of the gaining side."""
    color = f.color if f.kind == "open_file" else bool(beneficiary(f))
    if f.kind.endswith("file"):
        targets = chess.BB_FILES[f.where]
        pieces = board.pieces(chess.ROOK, color) | board.pieces(chess.QUEEN, color)
    else:
        targets = chess.BB_SQUARES[f.where]
        light = targets & chess.BB_LIGHT_SQUARES
        shade = chess.BB_LIGHT_SQUARES if light else chess.BB_DARK_SQUARES
        bishops = board.pieces_mask(chess.BISHOP, color) & shade
        pieces = board.pieces(chess.KNIGHT, color) | chess.SquareSet(bishops)
    plain = {s: r for s in pieces if (r := _reach(board, s, targets, False)) is not None}
    safe = [r for s in pieces if (r := _reach(board, s, targets, True)) is not None]
    if not plain:
        return NONE, min(safe, default=NONE), 0
    start = min(plain, key=lambda s: (plain[s], s))
    if plain[start] == 0:
        ok = concepts.see(board, start, not color) == 0
    else:
        moves = route(board, start, targets, False)
        ok = bool(moves) and concepts._arrives_safely(board, start, moves[-1].to_square)
    return plain[start], min(safe, default=NONE), int(ok)


def features(board: chess.Board, f: Finding, use: float) -> dict[str, float]:
    """The model's inputs for one finding. Reach is capped at 4 when no piece gets there."""
    reach, safe, ok = _arrival(board, f)
    phase = sum(p.piece_type not in (chess.PAWN, chess.KING) for p in board.piece_map().values())
    row = {"use": use, "used": float(use > 0), "reach": reach, "safe_reach": safe}
    row |= {"see_arrival": ok, "pieces": len(board.piece_map()), "phase": phase}
    row |= {"center": center(f)} | {f"kind_{k}": int(f.kind == k) for k in KINDS}
    return row


def fit_logistic(x: np.ndarray, y: np.ndarray, l2: float = L2, steps: int = 50) -> np.ndarray:
    """Weights, intercept first, by Newton steps. L2 on the slopes only."""
    a = np.column_stack([np.ones(len(x)), x])
    w, ridge = np.zeros(a.shape[1]), np.diag([0.0] + [l2] * x.shape[1])
    for _ in range(steps):
        p = 1 / (1 + np.exp(-np.clip(a @ w, -30, 30)))
        grad = a.T @ (p - y) + ridge @ w
        hess = a.T @ (a * (p * (1 - p))[:, None]) + ridge + 1e-9 * np.eye(len(w))
        w = w - np.linalg.solve(hess, grad)
    return w


def _logit(p: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.asarray(np.log(p / (1 - p)))


def slope(p: np.ndarray, y: np.ndarray) -> float:
    """Calibration slope: the label regressed on logit p by logistic regression."""
    return float(fit_logistic(_logit(p)[:, None], y, l2=1e-3)[1])


def folds(groups: Sequence[str], k: int = FOLDS, seed: int = SEED) -> list[int]:
    """A fold per row. Positions are shuffled with `seed` and dealt round robin."""
    keys = sorted(set(groups))
    random.Random(seed).shuffle(keys)
    fold = {g: i % k for i, g in enumerate(keys)}
    return [fold[g] for g in groups]


def _scores(train: np.ndarray, y: np.ndarray, test: np.ndarray) -> np.ndarray:
    mean, std = train.mean(0), train.std(0) + 1e-9
    w = fit_logistic((train - mean) / std, y)
    return np.asarray(w[0] + ((test - mean) / std) @ w[1:])


def _platt(x: np.ndarray, y: np.ndarray, groups: Sequence[str], test: np.ndarray) -> np.ndarray:
    """Calibrated p for `test`: Platt fit on inner grouped out-of-fold scores of the training rows."""
    inner, cut = np.zeros(len(y)), np.array(folds(groups))
    for k in range(FOLDS):
        if (cut == k).any() and (cut != k).any():
            inner[cut == k] = _scores(x[cut != k], y[cut != k], x[cut == k])
    a, b = fit_logistic(inner[:, None], y, l2=1e-3)
    return np.asarray(1 / (1 + np.exp(-(a + b * _scores(x, y, test)))))


def out_of_fold(rows: Rows) -> dict[str, np.ndarray]:
    """Out-of-fold p for the logistic model and LightGBM, and the training base rate per row."""
    x = np.array([[r[c] for c in FEATURES] for r in rows], dtype=float)
    y = np.array([r["meaningful"] for r in rows], dtype=float)
    groups, cut = [r["fen"] for r in rows], np.array(folds([r["fen"] for r in rows]))
    out = {k: np.zeros(len(rows)) for k in ("p", "lgbm", "base")}
    params = {"objective": "binary", "num_leaves": 4, "min_data_in_leaf": 10, "verbose": -1}
    params |= {"learning_rate": 0.05, "seed": SEED, "deterministic": True, "num_threads": 2}
    for k in range(FOLDS):
        tr, te = cut != k, cut == k
        inner = [g for g, t in zip(groups, tr, strict=True) if t]
        out["p"][te] = _platt(x[tr], y[tr], inner, x[te])
        out["base"][te] = y[tr].mean()
        booster = lgb.train(params, lgb.Dataset(x[tr], y[tr]), num_boost_round=200)
        out["lgbm"][te] = np.asarray(booster.predict(x[te]))
    return out


def removed_at_recall(pos: Sequence[float], neg: Sequence[float]) -> float:
    """Share of not-meaningful findings below the cut that keeps 90% of the meaningful ones."""
    cut = threshold(pos)
    return sum(v < cut for v in neg) / len(neg)


def source_checks(
    p: np.ndarray, y: np.ndarray, pieces: np.ndarray, base: np.ndarray
) -> dict[str, Any]:
    """The five gate checks on one label source."""
    pos, neg = list(p[y == 1]), list(p[y == 0])
    a, pa = round(auc(pos, neg), 3), round(auc(list(pieces[y == 1]), list(pieces[y == 0])), 3)
    s, removed = round(slope(p, y), 3), round(float(removed_at_recall(pos, neg)), 3)
    brier = round(float(np.mean((p - y) ** 2)), 4)
    base_brier = round(float(np.mean((base - y) ** 2)), 4)
    checks = {
        "auc": a >= GATE_AUC,
        "margin": a - pa >= GATE_MARGIN,
        "slope": SLOPE[0] <= s <= SLOPE[1],
        "brier": brier < base_brier,
        "removed": removed >= GATE_REMOVED,
    }
    return {"meaningful": len(pos), "not_meaningful": len(neg), "auc": a, "pieces_auc": pa} | {
        "slope": s,
        "brier": brier,
        "base_brier": base_brier,
        "removed": removed,
        "checks": checks,
    }


def verdict(by_source: Mapping[str, Mapping[str, Any]]) -> tuple[str, bool]:
    """Pass needs every check on both sources. A leak reads G5d alone. Returns (verdict, leak)."""
    leak = by_source["round2"]["auc"] - by_source["g5d"]["auc"] >= LEAK
    read = ["g5d"] if leak else ["g5d", "round2"]
    ok = all(all(by_source[s]["checks"].values()) for s in read)
    return ("pass" if ok else "fail"), leak


def g5d_rows(audit: Path, lines: Mapping[str, list[list[str]]]) -> Rows:
    """Shrish's G5d square and file labels with features. `lines` holds the use test lines."""
    rows = []
    for fen, items in labelled(audit).items():
        board = chess.Board(fen)
        pv = [[chess.Move.from_uci(m) for m in line] for line in lines.get(fen, [])]
        for item in (i for i in items if i["kind"] in SQUARE_FILE):
            f = item["finding"]
            base = {"source": "g5d", "fen": fen, "kind": f.kind, "claim": item["claim"]}
            rows.append(
                base
                | {"meaningful": int(item["meaningful"])}
                | features(board, f, use_score(board, pv, f))
            )
    return rows


def round2_rows(folder: Path) -> Rows:
    """Claude's round 2 square and file labels with features. Use scores come from `labels.csv`."""
    review = json.loads((folder / "review.json").read_text("utf-8"))
    rows = []
    with (folder / "labels.csv").open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["kind"] not in SQUARE_FILE or r["id"] not in review:
                continue
            fen = fen_of(r["analysis_url"])
            board = chess.Board(fen)
            f = parse_claim(board, r["kind"], r["claim"])
            base = {"source": "round2", "fen": fen, "kind": f.kind, "claim": r["claim"]}
            meaningful = int(r["meaning"] == "meaningful")
            rows.append(base | {"meaningful": meaningful} | features(board, f, float(r["use"])))
    return rows


def _block(rows: Rows, p: np.ndarray, base: np.ndarray, lgbm: np.ndarray) -> dict[str, Any]:
    y = np.array([r["meaningful"] for r in rows], dtype=float)
    out = source_checks(p, y, np.array([r["pieces"] for r in rows], dtype=float), base)
    out["lgbm_auc"] = round(auc(list(lgbm[y == 1]), list(lgbm[y == 0])), 3)
    single = {}
    for c in SIGNALS:
        a = auc(
            [r[c] for r in rows if r["meaningful"]], [r[c] for r in rows if not r["meaningful"]]
        )
        single[c] = round(a, 3)
    out["signal_auc"] = single
    out["best_signal"] = max(max(a, 1 - a) for a in single.values())
    return out


def summarize(rows: Rows) -> dict[str, Any]:
    """Pooled model scored per source, the gate, weights, and single-source models."""
    oof = out_of_fold(rows)
    by: dict[str, Any] = {}
    for s in ("g5d", "round2"):
        m = np.array([r["source"] == s for r in rows])
        part = [r for r in rows if r["source"] == s]
        by[s] = _block(part, oof["p"][m], oof["base"][m], oof["lgbm"][m])
        alone = out_of_fold(part)
        by[s]["trained_alone"] = _block(part, alone["p"], alone["base"], alone["lgbm"])["auc"]
    result, leak = verdict(by)
    x = np.array([[r[c] for c in FEATURES] for r in rows], dtype=float)
    w = fit_logistic((x - x.mean(0)) / (x.std(0) + 1e-9), np.array([r["meaningful"] for r in rows]))
    challenger = all(by[s]["lgbm_auc"] - by[s]["auc"] >= CHALLENGER for s in by)
    return {"gate": result, "leak": leak, "challenger_wins": challenger, "sources": by} | {
        "weights": {"intercept": round(float(w[0]), 3)}
        | {c: round(float(v), 3) for c, v in zip(FEATURES, w[1:], strict=True)},
        "folds": FOLDS,
        "seed": SEED,
        "l2": L2,
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Build the feature table, run the grouped folds and print the gate summary."""
    p = argparse.ArgumentParser(prog="premove_ml.finding_model", description=__doc__.split("\n")[0])
    p.add_argument("--audit", type=Path, required=True, help="G5d audit folder, read only.")
    p.add_argument("--round", type=Path, required=True, help="Label round 2 folder, read only.")
    p.add_argument("--engine", type=Path, default=ENGINE_JS, help="stockfish-19-lite-single.js")
    p.add_argument("--node", default="node")
    p.add_argument("--out", type=Path, default=OUT_DIR)
    p.add_argument("--workers", type=int, default=2, choices=(1, 2))
    args = p.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    cache = args.out / "g5d-lines.json"
    lines = json.loads(cache.read_text("utf-8")) if cache.exists() else {}
    missing = [fen for fen in labelled(args.audit) if fen not in lines]
    if missing:
        if not args.engine.exists():
            print(f"error: no engine at {args.engine}.", file=sys.stderr)
            return 1
        lines |= engine_lines(missing, lambda: open_engine(args.node, args.engine), args.workers)
        _write_json(cache, lines)
    rows = g5d_rows(args.audit, lines) + round2_rows(args.round)
    result = summarize(rows) | {"engine": engine_info(args.node, args.engine)}
    with (args.out / "rows.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    _write_json(args.out / "summary.json", result)
    print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
