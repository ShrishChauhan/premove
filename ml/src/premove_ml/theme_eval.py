"""Score the rule-based theme tagger against the Lichess themes on one split.

Run from the repo root:

    uv run --package premove-ml python -m premove_ml.theme_eval

The script prints counts only. It never prints a puzzle row. With `--misses N` it writes
up to N puzzle ids per theme and error kind to a file. Open an id at
https://lichess.org/training/<id> to see why a rule missed.
"""

import argparse
import json
import sys
import time
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

import duckdb
import mlflow

from premove_chess.themes import RULES_VERSION, THEMES, Theme, tag_puzzle
from premove_ml.paths import DATA_DIR, MLRUNS_DIR
from premove_ml.split import SPLIT_RULE_VERSION, Split
from premove_ml.tracking import git_commit, start_run

BATCH_ROWS = 10_000
PROGRESS_EVERY = 50_000


@dataclass
class Counts:
    """True positives, false positives and false negatives for one theme."""

    tp: int = 0
    fp: int = 0
    fn: int = 0

    @property
    def support(self) -> int:
        """Puzzles that have the theme."""
        return self.tp + self.fn

    @property
    def precision(self) -> float:
        """Share of tagged puzzles that have the theme. 0 when nothing was tagged."""
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else 0.0

    @property
    def recall(self) -> float:
        """Share of puzzles with the theme that were tagged. 0 when no puzzle has it."""
        return self.tp / self.support if self.support else 0.0

    @property
    def f1(self) -> float:
        """Harmonic mean of precision and recall. 0 when both are 0."""
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if p + r else 0.0


@dataclass
class Evaluation:
    """The result of one scoring run. Holds counts and ids, never a puzzle row."""

    counts: dict[Theme, Counts] = field(default_factory=lambda: {t: Counts() for t in THEMES})
    overlap: dict[Theme, dict[Theme, int]] = field(default_factory=dict)
    """Predicted theme, then true theme, then the number of puzzles with both."""
    misses: dict[Theme, dict[str, list[str]]] = field(
        default_factory=lambda: {t: {"false_positive": [], "false_negative": []} for t in THEMES}
    )
    rows: int = 0
    skipped: int = 0
    """Puzzles with an illegal move. Not scored."""
    seconds: float = 0.0

    def add(
        self, truth: Iterable[str], pred: frozenset[Theme], puzzle_id: str = "", misses: int = 0
    ) -> None:
        """Score one puzzle. Themes outside the 10 are ignored."""
        true = {t for t in THEMES if t in set(truth)}
        self.rows += 1
        for theme in THEMES:
            kind = None
            if theme in pred and theme in true:
                self.counts[theme].tp += 1
            elif theme in pred:
                self.counts[theme].fp += 1
                kind = "false_positive"
            elif theme in true:
                self.counts[theme].fn += 1
                kind = "false_negative"
            if kind and len(self.misses[theme][kind]) < misses:
                self.misses[theme][kind].append(puzzle_id)
        for p in pred:
            row = self.overlap.setdefault(p, {})
            for t in true:
                row[t] = row.get(t, 0) + 1


def score(pairs: Iterable[tuple[Iterable[str], frozenset[Theme]]]) -> dict[Theme, Counts]:
    """Count hits and misses per theme.

    Args:
        pairs: (true themes, predicted themes) per puzzle. True themes may hold any Lichess
            theme. Only the 10 tagger themes count.

    Returns:
        Counts for each of the 10 themes.
    """
    result = Evaluation()
    for truth, pred in pairs:
        result.add(truth, pred)
    return result.counts


def macro_f1(counts: dict[Theme, Counts]) -> float:
    """Mean of the per-theme F1. Every theme weighs the same."""
    return sum(c.f1 for c in counts.values()) / len(counts)


def micro_f1(counts: dict[Theme, Counts]) -> float:
    """F1 over the summed counts of all themes. Common themes weigh more."""
    return Counts(
        tp=sum(c.tp for c in counts.values()),
        fp=sum(c.fp for c in counts.values()),
        fn=sum(c.fn for c in counts.values()),
    ).f1


def evaluate(
    parquet: Path,
    split: Split,
    *,
    limit: int | None = None,
    misses: int = 0,
    progress_every: int = PROGRESS_EVERY,
) -> Evaluation:
    """Tag every puzzle of one split and score the tags against the Lichess themes.

    Every puzzle counts, also those with none of the 10 themes, so precision is real.

    Args:
        parquet: The puzzle Parquet from `premove_ml.puzzles`.
        split: The split to read. Read "test" only for the final number in a model card.
        limit: Score only the first N puzzles by md5 of PuzzleId. The sample never changes.
        misses: Keep up to this many puzzle ids per theme and error kind.
        progress_every: Print a progress line after this many puzzles.

    Returns:
        Counts, overlap, kept ids, row and skip counts, and the run time.
    """
    con = duckdb.connect()
    con.execute("SET enable_progress_bar = false")
    source = "'" + parquet.as_posix().replace("'", "''") + "'"
    query = f"SELECT PuzzleId, FEN, Moves, Themes FROM {source} WHERE split = ?"
    if limit is not None:
        query += f" ORDER BY md5(PuzzleId) LIMIT {int(limit)}"
    count = con.execute(f"SELECT count(*) FROM ({query})", [split]).fetchone()
    total = int(count[0]) if count else 0

    result = Evaluation()
    started = time.perf_counter()
    done = 0
    cursor = con.execute(query, [split])
    while batch := cursor.fetchmany(BATCH_ROWS):
        for puzzle_id, fen, moves, themes in batch:
            done += 1
            try:
                pred = tag_puzzle(fen, moves)
            except ValueError:
                result.skipped += 1
            else:
                result.add((themes or "").split(), pred, puzzle_id, misses)
            if done % progress_every == 0:
                elapsed = time.perf_counter() - started
                left = elapsed / done * (total - done)
                print(f"{done:,} of {total:,} puzzles, {elapsed:.0f} s, about {left:.0f} s left")
    result.seconds = round(time.perf_counter() - started, 1)
    return result


def _table(result: Evaluation) -> str:
    lines = ["| Theme | Support | Precision | Recall | F1 |", "|---|---|---|---|---|"]
    for theme, c in result.counts.items():
        lines.append(
            f"| {theme} | {c.support:,} | {c.precision:.2f} | {c.recall:.2f} | {c.f1:.2f} |"
        )
    lines.append(f"| macro F1 | | | | {macro_f1(result.counts):.2f} |")
    lines.append(f"| micro F1 | | | | {micro_f1(result.counts):.2f} |")
    return "\n".join(lines)


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--split", default="validation", choices=["train", "validation", "test"])
    parser.add_argument("--limit", type=int, help="score a fixed sample of N puzzles")
    parser.add_argument("--misses", type=int, default=0, help="ids to keep per theme and kind")
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR, help="data folder")
    parser.add_argument("--mlruns-dir", type=Path, default=MLRUNS_DIR, help="MLflow store")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Score the rules, write the JSON report and log one MLflow run.

    Returns:
        0 on success, 1 when the puzzle file is missing.
    """
    args = _parse_args(argv)
    parquet = args.data_dir / "puzzles" / "puzzles.parquet"
    if not parquet.exists():
        print(f"error: {parquet} not found. Run premove_ml.puzzles first.", file=sys.stderr)
        return 1
    manifest_path = parquet.with_name("manifest.json")
    manifest = json.loads(manifest_path.read_text("utf-8")) if manifest_path.exists() else {}

    result = evaluate(parquet, args.split, limit=args.limit, misses=args.misses)
    commit = git_commit()
    out_dir = args.data_dir / "eval"
    out_dir.mkdir(parents=True, exist_ok=True)
    report = {
        "rules_version": RULES_VERSION,
        "git_commit": commit,
        "split": args.split,
        "split_rule": SPLIT_RULE_VERSION,
        "limit": args.limit,
        "data_sha256": manifest.get("sha256"),
        "rows": result.rows,
        "skipped": result.skipped,
        "seconds": result.seconds,
        "macro_f1": macro_f1(result.counts),
        "micro_f1": micro_f1(result.counts),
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
            for t, c in result.counts.items()
        },
        "overlap": result.overlap,
    }
    report_path = out_dir / f"theme-rules-{args.split}.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", "utf-8")
    if args.misses:
        misses_path = out_dir / "theme-rules-misses.json"
        misses_path.write_text(json.dumps(result.misses, indent=2) + "\n", "utf-8")

    with start_run("theme-rules", args.mlruns_dir):
        mlflow.log_params(
            {
                "rules_version": RULES_VERSION,
                "git_commit": commit,
                "split": args.split,
                "split_rule": SPLIT_RULE_VERSION,
                "limit": args.limit,
                "data_sha256": manifest.get("sha256"),
            }
        )
        metrics: dict[str, float] = {
            "rows": result.rows,
            "skipped": result.skipped,
            "seconds": result.seconds,
            "macro_f1": report["macro_f1"],
            "micro_f1": report["micro_f1"],
        }
        for t, c in result.counts.items():
            metrics |= {
                f"{t}_precision": c.precision,
                f"{t}_recall": c.recall,
                f"{t}_f1": c.f1,
                f"{t}_support": c.support,
            }
        mlflow.log_metrics(metrics)

    print(_table(result))
    print(
        f"Rules {RULES_VERSION}, {args.split}: {result.rows:,} puzzles, {result.skipped} skipped."
    )
    print(f"Done in {result.seconds} s. Wrote {report_path}.")
    if args.misses:
        print(f"Wrote up to {args.misses} ids per theme and kind to theme-rules-misses.json.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
