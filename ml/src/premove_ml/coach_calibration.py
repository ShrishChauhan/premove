"""Fact calibration and layer ablations, with no LLM (G2f1, design section 9.3).

Calibration: on the pairs v3 calibration split, every claim-carrying fact is stated (no kind
held) and labelled by the 1,000,000-node verifier and the tablebase, as in the agreement
check. The kept facts as a whole must have at most `ALPHA` error with 95% confidence (the
one-sided Clopper-Pearson upper bound). A kind whose observed error rate is over `ALPHA` is
held. If the kept pool's bound is still over `ALPHA`, kinds with the highest error rate are
held until it is not. A per-kind bound would need 149 error-free facts for every kind, which
600 pairs give for none (see `decide`). The fresh test split then checks the kept facts.

Ablations, on the test split: all layers, no filter (no kind held), no probes (no threat,
prevention or refutation facts), no relations (no relation reasons). Each gives facts per
pair, fact error with its bound, and the share of unclear answer plans.

Usage:
    uv run --package premove-ml python -m premove_ml.coach_calibration --split calibration
    uv run --package premove-ml python -m premove_ml.coach_calibration --split test
"""

import argparse
import json
import math
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import chess

from premove_chess.coach_facts import HELD_KINDS, REASON_KINDS, Oracle, facts
from premove_chess.coach_plan import answer_plan
from premove_chess.tablebase import Tablebase
from premove_ml.coach_claims import Claim, Verdict, verify
from premove_ml.coach_eval import OUT_DIR, load_pairs

ALPHA = 0.02
CONFIDENCE = 0.95
VERSION = "v1"
PROBE_KINDS = ("threat", "prevents", "refutes")
ABLATIONS = ("all", "no_filter", "no_probes", "no_relations")


def _binom_cdf(k: int, n: int, p: float) -> float:
    """P(X <= k) for X ~ Binomial(n, p), summed in log space."""
    if p <= 0:
        return 1.0
    if p >= 1:
        return 1.0 if k >= n else 0.0
    total = 0.0
    for i in range(k + 1):
        log = (
            math.lgamma(n + 1)
            - math.lgamma(i + 1)
            - math.lgamma(n - i + 1)
            + i * math.log(p)
            + (n - i) * math.log1p(-p)
        )
        total += math.exp(log)
    return min(total, 1.0)


def upper_bound(errors: int, n: int, confidence: float = CONFIDENCE) -> float:
    """One-sided Clopper-Pearson upper bound of an error rate. NaN with no facts.

    It is the p where P(X <= errors) = 1 - confidence, found by bisection.
    """
    if n == 0:
        return float("nan")
    if errors >= n:
        return 1.0
    low, high = errors / n, 1.0
    for _ in range(60):
        mid = (low + high) / 2
        if _binom_cdf(errors, n, mid) > 1 - confidence:
            low = mid
        else:
            high = mid
    return high


def decide(counts: Mapping[str, tuple[int, int]], alpha: float = ALPHA) -> dict[str, Any]:
    """Keep or hold each kind. `counts` maps a kind to (facts, errors).

    1. A kind whose observed error rate is over `alpha` is held.
    2. While the kept facts' pooled bound is over `alpha`, the kept kind with the highest
       observed error rate is held too.
    Returns per kind: facts, errors, own bound, rule (kept, rate or pool), kept. The key
    "_kept" holds the kept facts, errors and pooled bound.
    """
    rows: dict[str, Any] = {}
    for kind, (n, e) in sorted(counts.items()):
        over = n > 0 and e / n > alpha
        bound = upper_bound(e, n)
        rows[kind] = {
            "facts": n,
            "errors": e,
            "bound": round(bound, 4),
            "rule": "rate" if over else "kept",
            "kept": not over and n > 0,
        }

    def pool() -> tuple[int, int]:
        kept = [counts[k] for k, r in rows.items() if r["kept"]]
        return sum(n for n, _ in kept), sum(e for _, e in kept)

    while True:
        n, e = pool()
        if n == 0 or upper_bound(e, n) <= alpha:
            break
        worst = max(
            (k for k, r in rows.items() if r["kept"]),
            key=lambda k: (counts[k][1] / counts[k][0], rows[k]["bound"]),
        )
        rows[worst].update(rule="pool", kept=False)
    n, e = pool()
    rows["_kept"] = {"facts": n, "errors": e, "bound": round(upper_bound(e, n), 4) if n else None}
    return rows


def _verdicts(
    found: Sequence[Any], fen: str, move: str, verifier: Oracle, tablebase: Tablebase | None
) -> list[tuple[str, Verdict]]:
    out = []
    for f in found:
        if f.claim is None:
            continue
        fields = {k: v for k, v in f.claim.items() if k != "type"}
        claim = Claim(1, str(f.claim["type"]), fields)
        out.append((f.kind, verify(claim, fen, move, verifier, tablebase)))
    return out


def pair_rows(
    fen: str,
    move: str,
    oracle: Oracle,
    deep: Oracle | None,
    verifier: Oracle,
    tablebase: Tablebase | None,
    held: Sequence[str] = HELD_KINDS,
) -> dict[str, dict[str, Any]]:
    """Per ablation: facts stated, their verdicts, and whether the answer plan is unclear."""
    every = facts(fen, move, oracle, deep=deep, tablebase=tablebase, held=())
    configs = {
        "all": [f for f in every if f.kind not in held],
        "no_filter": every,
        "no_probes": [f for f in every if f.kind not in (*held, *PROBE_KINDS)],
        "no_relations": [f for f in every if f.kind not in (*held, *REASON_KINDS)],
    }
    after = chess.Board(fen)
    after.push_uci(move)
    verdicts = dict(_verdicts(every, fen, move, verifier, tablebase))
    out = {}
    for name, found in configs.items():
        out[name] = {
            "facts": len(found),
            "verdicts": [(f.kind, verdicts[f.kind]) for f in found if f.kind in verdicts],
            "unclear": answer_plan(found, after).unclear,
        }
    return out


def resume_rows(
    keys: Sequence[str], row: Callable[[str], dict[str, Any]], path: Path
) -> list[dict[str, Any]]:
    """Rows for `keys`, appended to a JSONL checkpoint one at a time.

    A run that stops (a crash, a dropped session) restarts where it stopped. A row holds
    only JSON values: verdicts are strings, so tuples come back as lists.
    """
    done: dict[str, dict[str, Any]] = {}
    if path.exists():
        for line in path.read_text("utf-8").splitlines():
            item = json.loads(line)
            done[item["key"]] = item["row"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as out:
        for key in keys:
            if key not in done:
                done[key] = json.loads(json.dumps(row(key)))
                out.write(json.dumps({"key": key, "row": done[key]}) + "\n")
                out.flush()
    return [done[k] for k in keys]


def _counts(rows: Sequence[Mapping[str, Any]], name: str) -> dict[str, tuple[int, int]]:
    counts: dict[str, list[int]] = {}
    for row in rows:
        for kind, verdict in row[name]["verdicts"]:
            if verdict == "unverifiable":
                continue
            c = counts.setdefault(kind, [0, 0])
            c[0] += 1
            c[1] += verdict == "incorrect"
    return {k: (n, e) for k, (n, e) in counts.items()}


def ablation_table(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Per ablation: facts per pair, fact error and its bound, and the unclear plan share."""
    out = {}
    for name in ABLATIONS:
        counts = _counts(rows, name)
        n = sum(c[0] for c in counts.values())
        e = sum(c[1] for c in counts.values())
        out[name] = {
            "facts_per_pair": round(sum(r[name]["facts"] for r in rows) / len(rows), 2),
            "checked_facts": n,
            "errors": e,
            "error_rate": round(e / n, 4) if n else None,
            "bound": round(upper_bound(e, n), 4) if n else None,
            "unclear_share": round(sum(r[name]["unclear"] for r in rows) / len(rows), 3),
        }
    return out


def main(argv: Sequence[str] | None = None) -> int:
    """Run the calibration or the test check. Returns the exit code."""
    from premove_chess.coach_facts import EngineOracle
    from premove_ml.cloud_eval import CloudEvalOracle
    from premove_ml.coach_eval import (
        DEEP_NODES,
        FACTS_NODES,
        VERIFY_FACTOR,
        pairs_path,
        pairs_sha256,
    )
    from premove_ml.tablebase import LichessTablebase
    from premove_ml.think_lines import open_engine
    from premove_ml.tracking import git_commit

    p = argparse.ArgumentParser(
        prog="premove_ml.coach_calibration", description=__doc__.split("\n")[0]
    )
    p.add_argument("--split", choices=("calibration", "test"), required=True)
    p.add_argument("--limit", type=int, default=None)
    args = p.parse_args(argv)
    pairs = load_pairs(args.split, OUT_DIR, "v3")[: args.limit]
    start = time.monotonic()
    engines = [open_engine() for _ in range(3)]
    table = LichessTablebase(OUT_DIR / "cache" / "tablebase.json")
    try:
        oracle = EngineOracle(engines[0], FACTS_NODES)
        deep = CloudEvalOracle(
            EngineOracle(engines[1], DEEP_NODES), OUT_DIR / "cache" / "cloud-eval.json"
        )
        verifier = EngineOracle(engines[2], FACTS_NODES * VERIFY_FACTOR)
        by_id = {x.pair_id: x for x in pairs}
        rows = resume_rows(
            list(by_id),
            lambda k: pair_rows(by_id[k].fen, by_id[k].move_uci, oracle, deep, verifier, table),
            OUT_DIR / f"rows-{VERSION}-{args.split}.jsonl",
        )
    finally:
        for engine in engines:
            engine.quit()
    report: dict[str, Any] = {
        "version": VERSION,
        "split": args.split,
        "pairs": len(pairs),
        "pairs_sha256": pairs_sha256(pairs_path(args.split, OUT_DIR, "v3")),
        "alpha": ALPHA,
        "confidence": CONFIDENCE,
        "commit": git_commit(),
    }
    if args.split == "calibration":
        kinds = decide(_counts(rows, "no_filter"))
        report["kinds"] = kinds
        report["kept_pool"] = kinds.pop("_kept")
        report["held"] = sorted(k for k, v in kinds.items() if not v["kept"])
    else:
        report["ablations"] = ablation_table(rows)
        kept = report["ablations"]["all"]
        report["test_check"] = kept["bound"] is not None and kept["bound"] <= ALPHA
    report["seconds"] = round(time.monotonic() - start, 1)
    name = "calibration" if args.split == "calibration" else "ablation"
    path: Path = OUT_DIR / f"{name}-{VERSION}.json"
    path.write_text(json.dumps(report, indent=2) + "\n", "utf-8", newline="\n")
    print(json.dumps({k: v for k, v in report.items() if k != "kinds"}, indent=1))
    for kind, row in report.get("kinds", {}).items():
        print(f"{kind:16} {row['facts']:5} {row['errors']:3} {row['bound']:.4f} {row['rule']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
