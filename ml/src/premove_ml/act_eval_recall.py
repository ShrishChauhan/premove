"""Outside recall check: our facts against ACT-Eval expert gold atoms (research cycle 9).

Every gate so far measured precision on labels of our own. ACT-Eval (arXiv 2608.04240) ships
short reasons that human experts gave for a move. This module lists our facts next to each
reason. A reader marks each reason, then `score` applies the gate.

Usage:
    uv run --package premove-ml python -m premove_ml.act_eval_recall dump --limit 5
    uv run --package premove-ml python -m premove_ml.act_eval_recall sheet
    uv run --package premove-ml python -m premove_ml.act_eval_recall score

The data comes from github.com/hebbarashwin/act_eval at `COMMIT`, annotations CC BY 4.0.
Never run its `restore_annotations.py`: it rebuilds copyrighted book text.
"""

import argparse
import json
import random
import sys
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import chess

from premove_chess.coach_facts import HELD_KINDS, EngineOracle, Oracle, facts
from premove_chess.slides import findings
from premove_chess.structures import structures
from premove_chess.tablebase import Tablebase
from premove_ml.paths import DATA_DIR

COMMIT = "4ffa8b37c58cfddc034f5a61bbc8ac18cd09f8bf"
"""The ACT-Eval commit the data files come from."""
SETS = ("textbook75", "candidates50")
"""The sets with gold atoms. Rates are reported per set, never merged into one."""
OUT_DIR = DATA_DIR / "act-eval-v1"

MARKS = ("certified", "uncertified", "contradicted", "missing")
"""What our output does with an atom. `uncertified` means only a held fact, a concept finding
or a structure covers it."""
CLASSES = (
    "tactic",
    "threat or defence",
    "king safety",
    "pawn structure",
    "piece activity",
    "plan or strategy",
    "endgame technique",
    "opening",
    "evaluation only",
    "other",
)
"""What a missing atom talks about."""

RECALL_GATE = 0.40
"""The least share of all atoms a certified fact covers."""
TARGET_SHARE = 0.15
"""A missing class with this share of all atoms becomes the next detector target. Uncertified
concepts with this share get priority in the next certification plan."""
POSITIONAL_SHARE = 0.10
"""Under this share of atoms, positional detector work stays behind the slow slides gate."""
SPOT_CHECK = 20
SEED = 9


@dataclass(frozen=True)
class Item:
    """One commented move and its gold atoms."""

    id: str
    dataset: str
    fen: str
    uci: str
    atoms: tuple[str, ...]


def load(folder: Path = OUT_DIR, sets: Sequence[str] = SETS) -> list[Item]:
    """The commented moves of each set, in file order.

    Raises:
        ValueError: A row's move is not legal in its position.
    """
    out = []
    for name in sets:
        for line in (folder / f"{name}.jsonl").read_text("utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if chess.Move.from_uci(row["move_uci"]) not in chess.Board(row["fen"]).legal_moves:
                raise ValueError(f"{row['id']}: illegal move {row['move_uci']}")
            atoms = tuple(str(a) for a in row["extracted"]["reasoning"])
            out.append(Item(row["id"], name, row["fen"], row["move_uci"], atoms))
    return out


def fact_row(
    item: Item, oracle: Oracle, deep: Oracle | None = None, tablebase: Tablebase | None = None
) -> dict[str, Any]:
    """Everything our code says about the move, with certified facts kept apart.

    Concept findings and structures come from the board after the move. `new` marks those the
    move creates, and `gone` lists those it removes.
    """
    board = chess.Board(item.fen)
    after = board.copy(stack=False)
    after.push(chess.Move.from_uci(item.uci))
    stated = facts(item.fen, item.uci, oracle, deep=deep, tablebase=tablebase)
    every = facts(item.fen, item.uci, oracle, deep=deep, tablebase=tablebase, held=())
    before_set, after_set = findings(board), findings(after)
    return {
        "id": item.id,
        "dataset": item.dataset,
        "fen": item.fen,
        "san": board.san(chess.Move.from_uci(item.uci)),
        "atoms": list(item.atoms),
        "certified": [f.text for f in stated],
        "held": [f.text for f in every if f.kind in HELD_KINDS],
        "concepts": [{"text": f.text(), "new": f not in before_set} for f in sorted(after_set)],
        "gone": [f.text() for f in sorted(before_set - after_set)],
        "structures": [
            f"{'White' if s.color == chess.WHITE else 'Black'} {s.kind}" for s in structures(after)
        ],
    }


def atom_ids(row: Mapping[str, Any]) -> list[str]:
    """One id per atom of a row, such as "textbook75-3#0"."""
    return [f"{row['id']}#{i}" for i in range(len(row["atoms"]))]


def sheet(rows: Iterable[Mapping[str, Any]]) -> str:
    """The match sheet: each position, our output, then the atoms to mark."""
    out = []
    for row in rows:
        concepts = [c["text"] + (" (new)" if c["new"] else "") for c in row["concepts"]]
        out += [
            f"## {row['id']}: {row['san']}",
            f"FEN {row['fen']}",
            "```",
            str(chess.Board(row["fen"])),
            "```",
            "Certified: " + " | ".join(row["certified"]),
            "Held: " + (" | ".join(row["held"]) or "none"),
            "Concepts: " + (", ".join(concepts) or "none"),
            "Gone: " + (", ".join(row["gone"]) or "none"),
            "Structures: " + (", ".join(row["structures"]) or "none"),
            *(f"- {i}: {a}" for i, a in zip(atom_ids(row), row["atoms"], strict=True)),
            "",
        ]
    return "\n".join(out)


def score(
    rows: Sequence[Mapping[str, Any]], marks: Mapping[str, Mapping[str, str]]
) -> dict[str, Any]:
    """Apply the gate and the decision rules.

    Args:
        rows: The rows of `fact_row`.
        marks: Atom id to its `mark`, plus a `cls` when the mark is `missing`.

    Raises:
        ValueError: An atom has no mark, a mark has no atom, or a value is unknown.
    """
    dataset = {a: row["dataset"] for row in rows for a in atom_ids(row)}
    if dataset.keys() != marks.keys():
        wrong = sorted(dataset.keys() ^ marks.keys())
        raise ValueError(f"{len(wrong)} atoms and marks do not pair up: {wrong[:5]}")
    for a, m in marks.items():
        if m["mark"] not in MARKS or (m["mark"] == "missing" and m.get("cls") not in CLASSES):
            raise ValueError(f"{a}: bad mark {dict(m)}")
    total = len(marks)
    if not total:
        raise ValueError("No atoms to score.")
    by_mark = Counter(m["mark"] for m in marks.values())
    missing = Counter(m["cls"] for m in marks.values() if m["mark"] == "missing")
    sets = {}
    for name in sorted(set(dataset.values())):
        mine = [marks[a]["mark"] for a in marks if dataset[a] == name]
        sets[name] = {
            "atoms": len(mine),
            "certified_recall": mine.count("certified") / len(mine),
            "any_recall": (mine.count("certified") + mine.count("uncertified")) / len(mine),
        }
    top = missing.most_common(1)
    positional = missing["pawn structure"] + missing["piece activity"]
    recall = by_mark["certified"] / total
    return {
        "atoms": total,
        "marks": {m: by_mark[m] for m in MARKS},
        "sets": sets,
        "certified_recall": recall,
        "missing": {c: missing[c] for c in CLASSES},
        "gate_contradictions": by_mark["contradicted"] == 0,
        "gate_recall": recall >= RECALL_GATE,
        "next_target": top[0][0] if top and top[0][1] / total >= TARGET_SHARE else None,
        "missing_positional_share": positional / total,
        "positional_waits": positional / total < POSITIONAL_SHARE,
        "certify_concepts_first": by_mark["uncertified"] / total >= TARGET_SHARE,
    }


def spot_check(ids: Iterable[str], n: int = SPOT_CHECK) -> list[str]:
    """The atoms Shrish checks: a fixed random sample."""
    pool = sorted(ids)
    return sorted(random.Random(SEED).sample(pool, min(n, len(pool))))


def _read(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]


def dump(items: Sequence[Item], path: Path) -> int:
    """Write one fact row per item with the product engine. Resumes from a partial file."""
    from premove_ml.cloud_eval import CloudEvalOracle
    from premove_ml.coach_eval import DEEP_NODES, FACTS_NODES
    from premove_ml.tablebase import LichessTablebase
    from premove_ml.think_lines import open_engine

    done = {r["id"] for r in _read(path)} if path.exists() else set()
    todo = [i for i in items if i.id not in done]
    if not todo:
        return 0
    cache = OUT_DIR / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    engines = [open_engine() for _ in range(2)]
    try:
        near = EngineOracle(engines[0], FACTS_NODES)
        deep = CloudEvalOracle(EngineOracle(engines[1], DEEP_NODES), cache / "cloud-eval.json")
        table = LichessTablebase(cache / "tablebase.json")
        with path.open("a", encoding="utf-8", newline="\n") as out:
            for item in todo:
                out.write(json.dumps(fact_row(item, near, deep, table)) + "\n")
                out.flush()
    finally:
        for engine in engines:
            engine.quit()
    return len(todo)


def main(argv: Sequence[str] | None = None) -> int:
    """Dump the facts, render the sheet or score the marks. Returns the exit code."""
    p = argparse.ArgumentParser(prog="premove_ml.act_eval_recall")
    p.add_argument("command", choices=("dump", "sheet", "score"))
    p.add_argument("--limit", type=int, default=None)
    args = p.parse_args(argv)
    path = OUT_DIR / "facts.jsonl"
    if args.command == "dump":
        n = dump(load()[: args.limit], path)
        print(f"{n} new rows in {path}")
        return 0
    rows = _read(path)
    if args.command == "sheet":
        (OUT_DIR / "sheet.md").write_text(sheet(rows), "utf-8", newline="\n")
        print(f"{sum(len(r['atoms']) for r in rows)} atoms in {OUT_DIR / 'sheet.md'}")
        return 0
    marks = {m["id"]: m for m in _read(OUT_DIR / "marks.jsonl")}
    result = {**score(rows, marks), "commit": COMMIT, "spot_check": spot_check(marks)}
    (OUT_DIR / "score.json").write_text(json.dumps(result, indent=2) + "\n", "utf-8", newline="\n")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
