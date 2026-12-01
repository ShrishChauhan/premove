"""Hand-labeled check: rules and LightGBM on positions before a real user's errors.

Run from the repo root:

    uv run --package premove-ml python -m premove_ml.hand_check sheet
    uv run --package premove-ml python -m premove_ml.hand_check score

Puzzles start after the opponent's mistake. The product labels the position before the
user's mistake, with the engine's best line. This check measures that gap on the fixture
user `thibault`. `sheet` fetches the 50 fixture games once with their Lichess analysis,
since the committed fixture dropped the best lines. It writes a CSV of positions before the
user's judged moves. A person fills the `labels` column. `score` then scores both methods.

A label is a space-separated list of themes, or `none` for a position with no theme.
"""

import argparse
import csv
import hashlib
import json
import sys
import urllib.request
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import chess
import numpy as np
import numpy.typing as npt

from premove_chess.themes import THEMES, Theme, tag_line
from premove_ml.features import line_features
from premove_ml.paths import DATA_DIR, ML_ROOT
from premove_ml.theme_eval import Counts, macro_f1, micro_f1
from premove_ml.theme_lgbm import (
    INPUT_COLUMNS,
    MODEL_DIR,
    PATTERN_THEMES,
    ThemeModels,
    served_tags,
)

USER = "thibault"
"""The fixture user. `packages/chess-core/fixtures/README.md` describes the games."""

SUMMARY = ML_ROOT.parent / "packages" / "chess-core" / "fixtures" / "lichess-50.summary.json"
GAMES = DATA_DIR / "hand-check" / "games.ndjson"
SHEET = ML_ROOT / "experiments" / "theme-lgbm" / "hand-labels.csv"
EXPORT_URL = "https://lichess.org/api/games/export/_ids?evals=true&literate=false&moves=true"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/130.0 Safari/537.36"
"""Lichess answers 404 to some default client user agents."""

POSITIONS = 100
MAX_SOLVER_MOVES = 4
"""Puzzle lines have at most about 4 solver moves. User lines are cut to match."""

JUDGMENT_ORDER = {"Blunder": 0, "Mistake": 1, "Inaccuracy": 2}
SHEET_COLUMNS = (
    "game_id",
    "ply",
    "judgment",
    "fen",
    "line",
    "url",
    "draft_labels",
    "draft_reason",
    "labels",
    "changed",
    "note",
)
"""`labels` and `changed` are the human's. `draft_` columns are a first guess to check."""


@dataclass(frozen=True)
class Candidate:
    """A position before one of the user's judged moves, with the Lichess best line."""

    game_id: str
    ply: int
    """The 1-based ply of the user's move."""
    judgment: str
    fen: str
    """The position before the move, user to move."""
    line: list[str]
    """The Lichess best line in UCI, cut to `MAX_SOLVER_MOVES`."""
    url: str


class Predictor(Protocol):
    """Anything that names pattern themes for rows in `INPUT_COLUMNS` order."""

    def predict(self, x: npt.NDArray[np.float32]) -> dict[Theme, npt.NDArray[np.bool_]]:
        """Yes or no per pattern theme."""
        ...


def uci_line(board: chess.Board, san: str) -> list[str]:
    """Convert a SAN line to UCI from `board`. Stops at the first move that does not parse."""
    board = board.copy(stack=False)
    out: list[str] = []
    for token in san.split():
        try:
            move = board.parse_san(token)
        except ValueError:
            break
        out.append(move.uci())
        board.push(move)
    return out


def cut_line(line: Sequence[str], max_solver_moves: int = MAX_SOLVER_MOVES) -> list[str]:
    """Keep the line up to the solver's `max_solver_moves`-th move. The solver moves first."""
    return list(line[: 2 * max_solver_moves - 1])


def _user_color(game: Mapping[str, Any], user: str) -> chess.Color | None:
    for name, color in (("white", chess.WHITE), ("black", chess.BLACK)):
        player = game.get("players", {}).get(name, {}).get("user", {})
        if str(player.get("id", "")).lower() == user.lower():
            return color
    return None


def candidates(games: Iterable[Mapping[str, Any]], user: str, limit: int) -> list[Candidate]:
    """List positions before the user's judged moves that have a Lichess best line.

    No filter on how the best line looks: quiet lines stay in, so the check sees positions
    with no tactic. Blunders and mistakes come first, then inaccuracies. Ties follow md5 of
    the game id and ply, so the pick never changes.
    """
    found: list[Candidate] = []
    for game in games:
        color = _user_color(game, user)
        if color is None:
            continue
        board = chess.Board()
        analysis = game.get("analysis") or []
        for i, san in enumerate(str(game.get("moves", "")).split()):
            entry = analysis[i] if i < len(analysis) else {}
            name = (entry.get("judgment") or {}).get("name")
            if board.turn == color and name in JUDGMENT_ORDER and entry.get("variation"):
                line = cut_line(uci_line(board, entry["variation"]))
                if line:
                    url = f"https://lichess.org/{game['id']}#{i}"
                    found.append(Candidate(game["id"], i + 1, name, board.fen(), line, url))
            board.push_san(san)

    def key(c: Candidate) -> tuple[int, str]:
        digest = hashlib.md5(f"{c.game_id}:{c.ply}".encode()).hexdigest()
        return JUDGMENT_ORDER[c.judgment], digest

    return sorted(found, key=key)[:limit]


def fetch_games(ids: Sequence[str], path: Path) -> None:
    """Download the games with their analysis once, as ndjson. Skips an existing file."""
    if path.exists():
        return
    request = urllib.request.Request(
        EXPORT_URL,
        data=",".join(ids).encode(),
        headers={"Accept": "application/x-ndjson", "User-Agent": USER_AGENT},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        body = response.read()
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_bytes(body)
    part.replace(path)


def write_sheet(found: Sequence[Candidate], path: Path) -> None:
    """Write the labeling sheet. The label columns start empty."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=SHEET_COLUMNS, lineterminator="\n")
        writer.writeheader()
        for c in found:
            row = dict.fromkeys(SHEET_COLUMNS, "")
            row |= {
                "game_id": c.game_id,
                "ply": str(c.ply),
                "judgment": c.judgment,
                "fen": c.fen,
                "line": " ".join(c.line),
                "url": c.url,
            }
            writer.writerow(row)


def parse_labels(text: str) -> frozenset[Theme]:
    """Read a label cell: themes, or `none`.

    Raises:
        ValueError: The cell is empty or names an unknown theme.
    """
    words = text.split()
    if not words:
        raise ValueError("empty label")
    if words == ["none"]:
        return frozenset()
    unknown = [w for w in words if w not in THEMES]
    if unknown:
        raise ValueError(f"unknown theme {unknown[0]}")
    return frozenset(w for w in THEMES if w in words)


def read_labels(path: Path) -> list[dict[str, str]]:
    """Read the labeled sheet. Every row needs a final label.

    Raises:
        ValueError: A row has no label or an unknown theme. The message names the row.
    """
    with path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for n, row in enumerate(rows, 1):
        if not row.get("labels", "").strip():
            raise ValueError(f"row {n} has no labels")
        try:
            parse_labels(row["labels"])
        except ValueError as e:
            raise ValueError(f"row {n}: {e}") from None
    return rows


def features_row(
    board: chess.Board, line: Sequence[str]
) -> tuple[npt.NDArray[np.float32], frozenset[Theme]]:
    """Build one model input row and the rule tags for a position and its line."""
    rules = tag_line(board, line)
    values = line_features(board, line)
    flags = {f"rule_{t}": int(t in rules) for t in THEMES}
    x = np.array([{**values, **flags}[c] for c in INPUT_COLUMNS], dtype=np.float32)
    return x, rules


def _method(preds: Sequence[frozenset[Theme]], truth: Sequence[frozenset[Theme]]) -> dict[str, Any]:
    counts = {t: Counts() for t in THEMES}
    none_rows = none_fired = 0
    for pred, true in zip(preds, truth, strict=True):
        for t in THEMES:
            c = counts[t]
            if t in pred and t in true:
                c.tp += 1
            elif t in pred:
                c.fp += 1
            elif t in true:
                c.fn += 1
        if not true:
            none_rows += 1
            none_fired += bool(pred)
    supported = {t: c for t, c in counts.items() if c.support}
    return {
        "macro_f1_7": macro_f1({t: counts[t] for t in PATTERN_THEMES}),
        "macro_f1_supported": macro_f1(supported) if supported else 0.0,
        "supported_themes": sorted(supported),
        "micro_f1": micro_f1(counts),
        "none_false_positive_rate": none_fired / none_rows if none_rows else 0.0,
        "themes": {
            t: {"tp": c.tp, "fp": c.fp, "fn": c.fn, "support": c.support, "f1": c.f1}
            for t, c in counts.items()
        },
    }


def score_rows(rows: Sequence[Mapping[str, str]], models: Predictor) -> dict[str, Any]:
    """Score the rules and the models against the human labels.

    Returns:
        Per method: counts per theme, 7-theme macro F1, and the share of `none` rows where the
        method named any theme. Also the row, `none` row and changed row counts.
    """
    truth: list[frozenset[Theme]] = []
    rules: list[frozenset[Theme]] = []
    xs: list[npt.NDArray[np.float32]] = []
    for row in rows:
        board = chess.Board(row["fen"])
        x, tags = features_row(board, row["line"].split())
        truth.append(parse_labels(row["labels"]))
        rules.append(tags)
        xs.append(x)
    pred = models.predict(np.stack(xs)) if xs else {}
    lgbm = [
        frozenset(t for t in THEMES if (t in pred and pred[t][i]) or (t not in pred and t in r))
        for i, r in enumerate(rules)
    ]
    return {
        "rows": len(rows),
        "none_rows": sum(not t for t in truth),
        "changed": sum(row.get("changed", "").strip().lower() == "yes" for row in rows),
        "rules": _method(rules, truth),
        "lightgbm": _method(lgbm, truth),
        "served": _method([served_tags(r, m) for r, m in zip(rules, lgbm, strict=True)], truth),
    }


def _table(result: Mapping[str, Any]) -> str:
    methods = ("rules", "lightgbm", "served")
    lines = [
        "| Theme | Support | Rules tp/fp/fn | LightGBM tp/fp/fn | Served tp/fp/fn |",
        "|---|---|---|---|---|",
    ]
    for t in THEMES:
        cells = [result[k]["themes"][t] for k in methods]
        counts = " | ".join(f"{c['tp']}/{c['fp']}/{c['fn']}" for c in cells)
        lines.append(f"| {t} | {cells[0]['support']} | {counts} |")
    keys = (
        ("macro_f1_supported", "macro F1, themes with support"),
        ("micro_f1", "micro F1"),
        ("none_false_positive_rate", "fires on none"),
    )
    for key, name in keys:
        values = " | ".join(f"{result[k][key]:.2f}" for k in methods)
        lines.append(f"| {name} | | {values} |")
    return "\n".join(lines)


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sheet = sub.add_parser("sheet")
    sheet.add_argument("--limit", type=int, default=POSITIONS)
    sheet.add_argument("--sheet", type=Path, default=SHEET)
    sheet.add_argument("--force", action="store_true", help="overwrite a sheet with labels")
    score = sub.add_parser("score")
    score.add_argument("--sheet", type=Path, default=SHEET)
    score.add_argument("--model-dir", type=Path, default=MODEL_DIR)
    score.add_argument("--data-dir", type=Path, default=DATA_DIR)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run `sheet` or `score`.

    Returns:
        0 on success. 1 when `sheet` would overwrite a sheet, or the sheet has an unlabeled row
        or an unknown theme.
    """
    args = _parse_args(argv)
    if args.command == "sheet":
        if args.sheet.exists() and not args.force:
            print(f"error: {args.sheet} exists and may hold labels. Pass --force.", file=sys.stderr)
            return 1
        ids = [g["id"] for g in json.loads(SUMMARY.read_text("utf-8"))]
        fetch_games(ids, GAMES)
        games = [json.loads(line) for line in GAMES.read_text("utf-8").splitlines() if line]
        found = candidates(games, USER, args.limit)
        write_sheet(found, args.sheet)
        by = {j: sum(c.judgment == j for c in found) for j in JUDGMENT_ORDER}
        print(f"{len(games)} games, {len(found)} positions ({by}). Wrote {args.sheet}.")
        return 0

    try:
        rows = read_labels(args.sheet)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    result = score_rows(rows, ThemeModels.load(args.model_dir))
    out = args.data_dir / "eval" / "theme-hand-check.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n", "utf-8")
    print(_table(result))
    print(
        f"{result['rows']} rows, {result['none_rows']} labeled none, "
        f"{result['changed']} drafts changed. Wrote {out}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
