"""Agreement of each relation fact with its independent judge check (G2a2).

Design section 9.2: a fact kind ships to the coach only when at least 98% of its facts pass
the judge's check, which shares no relation code with the facts. Each relation fact carries
the typed claim the judge would extract (`Fact.claim`), so this check needs no LLM.

Usage:
    uv run --package premove-ml python -m premove_ml.coach_agreement --limit 5
"""

import argparse
import json
import sys
import time
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

from premove_chess.coach_facts import EngineOracle, Oracle, facts
from premove_chess.tablebase import Tablebase
from premove_ml.cloud_eval import CloudEvalOracle
from premove_ml.coach_claims import Claim, Verdict, verify
from premove_ml.coach_eval import (
    DEEP_NODES,
    FACTS_NODES,
    OUT_DIR,
    PROMPTS_VERSION,
    VERIFY_FACTOR,
    load_pairs,
)
from premove_ml.tablebase import LichessTablebase

GATE = 0.98
"""The least share of facts of one kind that must pass the judge's check."""
SETS = (("validation", "v1"), ("test", "v1"), ("test", "v2"))
"""Every eval position: E7 validation and test, and the G0 test pairs."""


def fact_verdicts(
    pairs: Iterable[tuple[str, str]],
    oracle: Oracle,
    deep: Oracle | None,
    verifier: Oracle,
    tablebase: Tablebase | None = None,
) -> list[tuple[str, Verdict]]:
    """Each claim-carrying fact's kind and its judge verdict, over (FEN, move) pairs.

    Tablebase facts pass by construction, since the tablebase is exact and is their check too.
    """
    out: list[tuple[str, Verdict]] = []
    for fen, move in pairs:
        for f in facts(fen, move, oracle, deep=deep, tablebase=tablebase):
            if f.claim is None:
                continue
            fields = {k: v for k, v in f.claim.items() if k != "type"}
            out.append(
                (
                    f.kind,
                    verify(Claim(1, str(f.claim["type"]), fields), fen, move, verifier, tablebase),
                )
            )
    return out


def report(rows: Sequence[tuple[str, Verdict]]) -> dict[str, dict[str, Any]]:
    """Per kind: facts, verdict counts, agreement (correct over all) and whether it is held."""
    out: dict[str, dict[str, Any]] = {}
    for kind, verdict in rows:
        row = out.setdefault(kind, {"facts": 0, "correct": 0, "incorrect": 0, "unverifiable": 0})
        row["facts"] += 1
        row[verdict] += 1
    for row in out.values():
        row["agreement"] = row["correct"] / row["facts"]
        row["held"] = row["agreement"] < GATE
    return dict(sorted(out.items()))


def all_pairs(limit: int | None = None) -> list[tuple[str, str]]:
    """Every eval (FEN, move) once, in set order."""
    seen: dict[tuple[str, str], None] = {}
    for split, version in SETS:
        for pair in load_pairs(split, version=version):
            seen.setdefault((pair.fen, pair.move_uci), None)
    return list(seen)[:limit]


def main(argv: Sequence[str] | None = None) -> int:
    """Run the agreement check and write the report. Returns the exit code."""
    from premove_ml.think_lines import open_engine
    from premove_ml.tracking import git_commit

    p = argparse.ArgumentParser(
        prog="premove_ml.coach_agreement", description=__doc__.split("\n")[0]
    )
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--facts-nodes", type=int, default=FACTS_NODES)
    p.add_argument("--deep-nodes", type=int, default=DEEP_NODES)
    args = p.parse_args(argv)
    pairs = all_pairs(args.limit)
    start = time.monotonic()
    engines = [open_engine() for _ in range(3)]
    table = LichessTablebase(OUT_DIR / "cache" / "tablebase.json")
    try:
        deep = CloudEvalOracle(
            EngineOracle(engines[1], args.deep_nodes), OUT_DIR / "cache" / "cloud-eval.json"
        )
        rows = fact_verdicts(
            pairs,
            EngineOracle(engines[0], args.facts_nodes),
            deep,
            EngineOracle(engines[2], args.facts_nodes * VERIFY_FACTOR),
            table,
        )
    finally:
        for engine in engines:
            engine.quit()
    kinds = report(rows)
    out: dict[str, Any] = {
        "pairs": len(pairs),
        "prompts_version": PROMPTS_VERSION,
        "facts_nodes": args.facts_nodes,
        "deep_nodes": args.deep_nodes,
        "verify_nodes": args.facts_nodes * VERIFY_FACTOR,
        "gate": GATE,
        "commit": git_commit(),
        "seconds": round(time.monotonic() - start, 1),
        "tablebase_positions": table.asked,
        "kinds": kinds,
    }
    path: Path = OUT_DIR / f"agreement-{PROMPTS_VERSION}.json"
    path.write_text(json.dumps(out, indent=2) + "\n", "utf-8", newline="\n")
    for kind, row in kinds.items():
        flag = "HELD" if row["held"] else "ok"
        print(f"{kind:14} {row['facts']:5} {row['agreement']:7.1%}  {flag}")
    print(f"{len(pairs)} pairs. Report: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
