"""Claude label rounds for concept findings, with a sampled audit by Shrish (G5e part 3).

Plan: `plans/research-c1-label-rounds.md`. Rules: `ml/labels/guide.md`.
- Pass 1 recomputes every guide rule with its own code. It reads python-chess only, never
  `premove_chess.concepts`, so it does not share the detectors' blind spots.
- Pass 2 judges meaning from the guide's written heuristics.
- The sample takes a share per kind and every unsure label. Shrish answers it in `audit_ui`,
  which hides Claude's label until he answers. Kappa per kind and overall sets the gate.

Usage:
    uv run --package premove-ml python -m premove_ml.label_rounds --auto-label
    uv run --package premove-ml python -m premove_ml.label_rounds --sample-audit --seed 1
    uv run --package premove-ml python -m premove_ml.label_rounds --score-round
"""

import argparse
import json
import math
import random
import re
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import chess

from premove_ml.audit_ui import HIDDEN, fen_of
from premove_ml.sts_agreement import (
    ANSWER_FIELDS,
    AUDIT_DIR,
    AUDIT_LABELS,
    CLAIM_FIELDS,
    STS_DIR,
    _analysis,
    _read_csv,
    _write_csv,
    findings,
)

ROUND_DIR = STS_DIR / "label-round-v1"
LABEL_FIELDS = [
    "id",
    "kind",
    "analysis_url",
    "sentence",
    "claim",
    "verdict",
    "meaning",
    "confidence",
]
SPACE = {"hole", "outpost", "open_file", "half_open_file", "diagonal", "route"}
SQUARE_FILE = ("hole", "outpost", "open_file", "half_open_file")
RATE, DRIFT_RATE, MIN_PER_KIND, UNUSED_WEIGHT = 0.2, 0.4, 3, 4
SPARSE = 6
"""Pawns in all at or below which a board is a sparse endgame. One more is borderline."""
GATE_OVERALL, GATE_KIND = 0.8, 0.7
NOT_MEANINGFUL = ("not meaningful", "irrelevant", "minor", "no knight", "not relevant", "rank low")
"""Note phrases that mark a true finding as not meaningful."""

# Structure patterns as White holds them: own pawn squares, enemy pawn squares ("a|b" means
# either), then files with no own pawn and files with no enemy pawn.
PATTERNS = {
    "benoni": ("d5 e4", "c5 d6", "", "e"),
    "carlsbad": ("d4 e2|e3", "d5 c6|c7", "c", "e"),
    "caro-slav": ("c3 e3", "d5", "d", ""),
    "french-chain": ("d4 e5", "d5 e6", "", ""),
    "hanging-pawns": ("c4 d4", "", "be", "cd"),
    "iqp": ("d4|d5", "", "ce", "d"),
    "kings-indian-chain": ("d5 e4", "d6 e5", "", ""),
    "maroczy": ("c4 e4", "d6|d7", "d", "c"),
    "stonewall": ("d4 e3 f4", "", "", ""),
}


def _side(color: chess.Color) -> str:
    return "White" if color else "Black"


def _up(square: chess.Square, color: chess.Color) -> int:
    """Relative rank, 0 for the side's back rank."""
    return chess.square_rank(square) if color else 7 - chess.square_rank(square)


def _pawns_on(board: chess.Board, color: chess.Color, files: Sequence[int]) -> list[int]:
    return [
        chess.square_file(s)
        for s in board.pieces(chess.PAWN, color)
        if chess.square_file(s) in files
    ]


def _ups(
    board: chess.Board, color: chess.Color, of: chess.Color, files: Sequence[int]
) -> list[int]:
    """Relative ranks, as `of` counts them, of `color` pawns on `files`."""
    return [_up(s, of) for s in board.pieces(chess.PAWN, color) if chess.square_file(s) in files]


def _beside(file: int) -> list[int]:
    return [f for f in (file - 1, file + 1) if 0 <= f < 8]


def _pieces(board: chess.Board, color: chess.Color) -> int:
    return sum(len(board.pieces(t, color)) for t in (chess.KNIGHT, chess.BISHOP, chess.ROOK))


def _queenless(board: chess.Board, limit: int, either: bool) -> bool:
    if board.pieces(chess.QUEEN, chess.WHITE) or board.pieces(chess.QUEEN, chess.BLACK):
        return False
    few = [_pieces(board, c) <= limit for c in chess.COLORS]
    return any(few) if either else all(few)


def sparse(board: chess.Board) -> bool:
    """The guide's sparse endgame."""
    return chess.popcount(board.pawns) <= SPARSE or _queenless(board, 2, False)


def _user(board: chess.Board, color: chess.Color, square: chess.Square) -> bool:
    """A knight of `color`, or a bishop on the colour of `square`."""
    shade = (chess.square_file(square) + chess.square_rank(square)) % 2
    bishops = [b for b in board.pieces(chess.BISHOP, color) if (b % 8 + b // 8) % 2 == shade]
    return bool(board.pieces(chess.KNIGHT, color) or bishops)


def _reach(board: chess.Board, color: chess.Color) -> set[int]:
    out: set[int] = set()
    for s in board.pieces(chess.ROOK, color) | board.pieces(chess.QUEEN, color):
        targets = [t for t in board.attacks(s) if board.color_at(t) != color]
        out |= {chess.square_file(t) for t in [s, *targets]}
    return out


def _pawn_rules(board: chess.Board, color: chess.Color) -> set[tuple[str, str]]:
    out = set()
    for s in board.pieces(chess.PAWN, color):
        f, up = chess.square_file(s), _up(s, color)
        name = f"{_side(color)} {{}} pawn {chess.square_name(s)}"
        beside = _ups(board, color, color, _beside(f))
        if not beside:
            out.add(("isolated", name.format("isolated")))
        if len(_pawns_on(board, color, [f])) > 1:
            out.add(("doubled", name.format("doubled")))
        if all(r <= up for r in _ups(board, not color, color, [f, *_beside(f)])):
            out.add(("passed", name.format("passed")))
        stop = chess.square(f, chess.square_rank(s) + (1 if color else -1))
        sentry = board.attackers(not color, stop) & board.pieces(chess.PAWN, not color)
        if beside and min(beside) > up and sentry:
            out.add(("backward", name.format("backward")))
    return out


def _file_rules(board: chess.Board, color: chess.Color) -> set[tuple[str, str]]:
    out, reach = set(), _reach(board, color)
    for f in range(8):
        own, enemy = _pawns_on(board, color, [f]), _pawns_on(board, not color, [f])
        if f in reach and not own:
            kind = "half_open_file" if enemy else "open_file"
            text = "half-open file" if enemy else "open file"
            out.add((kind, f"{_side(color)} {text} {chess.FILE_NAMES[f]}"))
    for r in board.pieces(chess.ROOK, color):
        f = chess.square_file(r)
        if not _pawns_on(board, color, [f]):
            kind = "half-open" if _pawns_on(board, not color, [f]) else "open"
            out.add(("rook_file", f"{_side(color)} rook on {kind} file {chess.square_name(r)}"))
        enemy_king = board.king(not color)
        target = enemy_king is not None and _up(enemy_king, color) == 7
        if _up(r, color) == 6 and (target or 6 in _ups(board, not color, color, range(8))):
            out.add(("seventh", f"{_side(color)} rook on the seventh {chess.square_name(r)}"))
    return out


def _square_rules(board: chess.Board, color: chess.Color) -> set[tuple[str, str]]:
    out = set()
    for s in chess.SQUARES:
        f, up, name = chess.square_file(s), _up(s, color), chess.square_name(s)
        safe = all(r >= up for r in _ups(board, color, color, _beside(f)))
        if (
            not sparse(board)
            and 2 <= f <= 5
            and up in (2, 3)
            and board.color_at(s) != color
            and _user(board, not color, s)
            and _pawns_on(board, color, _beside(f))
            and safe
        ):
            out.add(("hole", f"{_side(color)} hole {name}"))
        enemy_safe = all(
            r >= _up(s, not color) for r in _ups(board, not color, not color, _beside(f))
        )
        guard = board.attackers(color, s) & board.pieces(chess.PAWN, color)
        piece = board.piece_at(s)
        no_pawn = piece is None or piece.piece_type != chess.PAWN
        if 3 <= up <= 5 and no_pawn and guard and enemy_safe and _user(board, color, s):
            mine = (
                piece and piece.color == color and piece.piece_type in (chess.KNIGHT, chess.BISHOP)
            )
            held = f" with its {chess.piece_name(piece.piece_type)}" if piece and mine else ""
            rim = " on the rim" if f in (0, 7) else ""
            out.add(("outpost", f"{_side(color)} outpost {name}{held}{rim}"))
    return out


def _move_rules(board: chess.Board, color: chess.Color) -> set[tuple[str, str]]:
    """Knight routes and levers, from the outpost rule and plain move geometry."""
    out = set()
    unsafe = chess.SquareSet()
    for p in board.pieces(chess.PAWN, not color):
        unsafe |= board.attacks(p)
    for kind, text in _square_rules(board, color):
        target = chess.parse_square(text.split()[2])
        if kind != "outpost" or " on the rim" in text or board.color_at(target) == color:
            continue
        for s in board.pieces(chess.KNIGHT, color):
            if target in chess.SquareSet(chess.BB_KNIGHT_ATTACKS[s]):
                continue
            for t in chess.SquareSet(chess.BB_KNIGHT_ATTACKS[s]):
                near = target in chess.SquareSet(chess.BB_KNIGHT_ATTACKS[t])
                if near and board.piece_at(t) is None and t not in unsafe:
                    names = f"{chess.square_name(s)}-{chess.square_name(t)}"
                    text_ = f"knight route {names} to outpost {chess.square_name(target)}"
                    out.add(("route", f"{_side(color)} {text_}"))
    up = 1 if color else -1
    for s in board.pieces(chess.PAWN, color):
        f, r = chess.square_file(s), chess.square_rank(s)
        steps = [1, 2] if _up(s, color) == 1 else [1]
        for n in steps:
            if any(board.piece_at(chess.square(f, r + up * i)) for i in range(1, n + 1)):
                break
            ahead = r + up * (n + 1)
            hits = [
                x
                for x in _beside(f)
                if 0 <= ahead < 8
                and board.piece_at(chess.square(x, ahead)) == chess.Piece(chess.PAWN, not color)
            ]
            if hits:
                to = chess.square_name(chess.square(f, r + up * n))
                out.add(("lever", f"{_side(color)} lever {chess.square_name(s)}-{to}"))
    return out


def _king_steps(board: chess.Board, color: chess.Color, target: chess.Square) -> int | None:
    """King moves to `target`, at most 4, over empty unguarded squares. None past 4."""
    king = board.king(color)
    if king is None:
        return None
    if king == target:
        return 0
    piece = board.piece_at(target)
    if piece and (piece.color == color or piece.piece_type != chess.PAWN):
        return None
    if not _king_stands(board, color, target):
        return None
    empty = board.copy(stack=False)
    empty.remove_piece_at(king)
    seen, frontier = {king}, [king]
    for n in range(1, 5):
        nxt = []
        for s in frontier:
            for t in chess.SquareSet(chess.BB_KING_ATTACKS[s]):
                if t == target:
                    return n
                free = empty.piece_at(t) is None and not empty.is_attacked_by(not color, t)
                if t not in seen and free:
                    seen.add(t)
                    nxt.append(t)
        frontier = nxt
    return None


def _king_stands(board: chess.Board, color: chess.Color, square: chess.Square) -> bool:
    """The king of `color` moved to `square` is not attacked there."""
    after = board.copy(stack=False)
    king = after.king(color)
    if king is not None:
        after.remove_piece_at(king)
    after.set_piece_at(square, chess.Piece(chess.KING, color))
    return not after.is_attacked_by(not color, square)


def _entry(board: chess.Board, color: chess.Color, s: chess.Square) -> bool:
    """The guide's entry square, before the reach test."""
    if _up(s, color) < 4 or board.color_at(s) == color:
        return False
    pawns = board.pieces(chess.PAWN, not color)
    if any(chess.square_distance(s, p) <= 1 for p in pawns):
        return True
    f, up = chess.square_file(s), _up(s, not color)
    beside = _ups(board, not color, not color, _beside(f))
    return 2 <= f <= 5 and up in (2, 3) and bool(beside) and all(r >= up for r in beside)


def _king_rules(board: chess.Board, color: chess.Color) -> set[tuple[str, str]]:
    """King routes: with no queen on, a king step one move nearer an entry square."""
    king = board.king(color)
    if board.pieces(chess.QUEEN, chess.WHITE) or board.pieces(chess.QUEEN, chess.BLACK):
        return set()
    if king is None:
        return set()
    entries = {e: _king_steps(board, color, e) for e in chess.SQUARES if _entry(board, color, e)}
    out = set()
    for t in chess.SquareSet(chess.BB_KING_ATTACKS[king]):
        piece = board.piece_at(t)
        if piece and (piece.color == color or piece.piece_type != chess.PAWN):
            continue
        if not _king_stands(board, color, t):
            continue
        after = board.copy(stack=False)
        after.remove_piece_at(t)
        after.set_piece_at(t, after.remove_piece_at(king))
        nearer = []
        for e, r in entries.items():
            if r and _king_steps(after, color, e) == r - 1:
                nearer.append((r - 1, e))
        if nearer:
            names = f"{chess.square_name(king)}-{chess.square_name(t)}"
            text = f"king route {names} to entry {chess.square_name(min(nearer)[1])}"
            out.add(("king_route", f"{_side(color)} {text}"))
    return out


def _line_rules(board: chess.Board, color: chess.Color) -> set[tuple[str, str]]:
    out = set()
    shades = {(b % 8 + b // 8) % 2 for b in board.pieces(chess.BISHOP, color)}
    if len(shades) == 2:
        out.add(("bishop_pair", f"{_side(color)} bishop pair"))
    for s in board.pieces(chess.BISHOP, color) | board.pieces(chess.QUEEN, color):
        f, r = chess.square_file(s), chess.square_rank(s)
        for step in (-1, 1):
            line = [
                chess.square(f + i, r + step * i)
                for i in range(-7, 8)
                if 0 <= f + i < 8 and 0 <= r + step * i < 8
            ]
            if len(line) >= 4 and not any(t in board.pieces(chess.PAWN, color) for t in line):
                piece = chess.piece_name(board.piece_type_at(s) or chess.BISHOP)
                ends = "-".join(chess.square_name(t) for t in (line[0], line[-1]))
                text = f"{piece} {chess.square_name(s)} on open diagonal {ends}"
                out.add(("diagonal", f"{_side(color)} {text}"))
    if _queenless(board, 2, True):
        return out
    for kind, (own, enemy, no_own, no_enemy) in PATTERNS.items():
        fits = all(_pawn_at(board, color, x, color) for x in own.split()) and all(
            _pawn_at(board, not color, x, color) for x in enemy.split()
        )
        clear = not _pawns_on(board, color, _files(no_own))
        if fits and clear and not _pawns_on(board, not color, _files(no_enemy)):
            out.add(("structure", f"{_side(color)} structure: {kind}"))
    return out


def _pawn_at(board: chess.Board, who: chess.Color, squares: str, holder: chess.Color) -> bool:
    """A pawn of `who` on one of `squares`, mirrored when Black holds the pattern."""
    names = [chess.parse_square(n) for n in squares.split("|")]
    names = names if holder else [chess.square_mirror(n) for n in names]
    return any(board.piece_at(n) == chess.Piece(chess.PAWN, who) for n in names)


def _files(letters: str) -> list[int]:
    return [chess.FILE_NAMES.index(x) for x in letters]


def rule_findings(board: chess.Board) -> set[tuple[str, str]]:
    """Pass 1: every finding the guide's rules give, as (kind, sentence)."""
    out: set[tuple[str, str]] = set()
    rules = (_pawn_rules, _file_rules, _square_rules, _move_rules, _line_rules, _king_rules)
    for color in chess.COLORS:
        for rule in rules:
            out |= rule(board, color)
    return out


def meaning(board: chess.Board, kind: str, text: str) -> tuple[str, bool]:
    """Pass 2: meaningful or not meaningful, and whether the call is borderline."""
    pawns = chess.popcount(board.pawns)
    borderline = kind in SPACE and pawns == SPARSE + 1
    color = text.startswith("White")
    if kind in SPACE and sparse(board):
        return "not meaningful", False
    if kind == "outpost" and " on the rim" in text:
        return "not meaningful", False
    if kind == "outpost" and not board.pieces(chess.KNIGHT, color):
        return ("meaningful" if "with its bishop" in text else "not meaningful"), True
    if kind == "hole" and not board.pieces(chess.KNIGHT, not color):
        held = board.color_at(chess.parse_square(text.split()[-1])) == (not color)
        return ("meaningful" if held else "not meaningful"), True
    return "meaningful", borderline


def label(board: chess.Board, kind: str, text: str) -> dict[str, str]:
    """Claude's label for one detector finding: verdict, meaning and confidence."""
    if (kind, text) not in rule_findings(board):
        return {"verdict": "incorrect", "meaning": "", "confidence": "unsure"}
    sense, borderline = meaning(board, kind, text)
    sure = "unsure" if borderline else "sure"
    return {"verdict": "correct", "meaning": sense, "confidence": sure}


def auto_label(fens: Sequence[str]) -> list[dict[str, str]]:
    """Every detector finding on each position, with Claude's label."""
    rows = []
    for n, fen in enumerate(fens, 1):
        board = chess.Board(fen)
        to_move = _side(board.turn)
        for i, (kind, text) in enumerate(findings(board), 1):
            row = {"id": f"{n}-{i}", "kind": kind, "analysis_url": _analysis(fen), "claim": text}
            row["sentence"] = f"Position {n}, {to_move} to move"
            rows.append(row | label(board, kind, text))
    return rows


def _weight(row: Mapping[str, str]) -> int:
    """Weight in the cut: a square or file finding no engine line uses counts 4 times (G5l)."""
    return UNUSED_WEIGHT if row["kind"] in SQUARE_FILE and row.get("use") == "0" else 1


def sample(
    labels: Sequence[Mapping[str, str]], seed: int, round_no: int = 1, size: int | None = None
) -> list[Mapping[str, str]]:
    """The audit share per kind (40% every third round), at least 3, plus every unsure label.

    With `size`, a larger sample is cut to `size` items by weighted draws (`_weight`).
    """
    rng = random.Random(seed)
    rate = DRIFT_RATE if round_no % 3 == 0 else RATE
    picked = [r for r in labels if r["confidence"] == "unsure"]
    for kind in sorted({r["kind"] for r in labels}):
        mine = [r for r in labels if r["kind"] == kind]
        rng.shuffle(mine)
        picked += mine[: max(MIN_PER_KIND, math.ceil(rate * len(mine)))]
    unique = list({r["id"]: r for r in picked}.values())
    rng.shuffle(unique)
    if size is not None and len(unique) > size:
        unique.sort(key=lambda r: rng.random() ** (1 / _weight(r)), reverse=True)
        unique = unique[:size]
    return unique


def kappa(a: Sequence[str], b: Sequence[str]) -> float | None:
    """Cohen's kappa. 1.0 when both raters give one same label throughout."""
    if not a:
        return None
    n = len(a)
    observed = sum(x == y for x, y in zip(a, b, strict=True)) / n
    chance = sum((a.count(c) / n) * (b.count(c) / n) for c in set(a) | set(b))
    return 1.0 if chance == 1 else round((observed - chance) / (1 - chance), 3)


def gate(overall: float | None, kinds: Mapping[str, float | None]) -> bool:
    """Overall kappa 0.8 or more and no kind below 0.7."""
    scores = [overall, *kinds.values()]
    known = [x for x in scores if x is not None]
    return len(known) == len(scores) and known[0] >= GATE_OVERALL and min(known) >= GATE_KIND


def write_sample(
    labels: Sequence[Mapping[str, str]],
    folder: Path,
    seed: int,
    round_no: int,
    size: int | None = None,
) -> int:
    """An `audit_ui` folder for the sample. Claude's labels go to the hidden file."""
    folder.mkdir(parents=True, exist_ok=True)
    picked = sample(labels, seed, round_no, size)
    rows = [
        {f: r.get(f, "") for f in CLAIM_FIELDS} | {"audit_id": r["id"], "your_verdict": ""}
        for r in picked
    ]
    _write_csv(folder / "audit-claims.csv", CLAIM_FIELDS, rows)
    _write_csv(folder / "audit-completeness.csv", ANSWER_FIELDS, [])
    hidden = {f"claim-{r['id']}": f"Claude: {r['verdict']}, {r['meaning']}" for r in picked}
    _write_json(folder / HIDDEN, hidden)
    _write_json(folder / "audit-labels.json", AUDIT_LABELS)
    return len(rows)


def _write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, indent=2) + "\n", "utf-8", newline="\n")


def _key(url: str, kind: str, text: str) -> tuple[str, str, str]:
    """Match by position, kind and the squares or file named. Old open-file texts name no side."""
    where = " ".join(re.findall(r"\b[a-h][1-8]\b", text)) or text.split()[-1]
    return fen_of(url), kind, where


def score(labels: Sequence[Mapping[str, str]], audit: Path) -> dict[str, Any]:
    """Kappa on the verdict, Claude against the audit answers, and agreement on meaning."""
    path = audit / "audit-notes.json"
    notes = json.loads(path.read_text("utf-8")) if path.exists() else {}
    mine: dict[tuple[str, str, str], Mapping[str, str]] = {}
    for r in labels:
        mine.setdefault(_key(r["analysis_url"], r["kind"], r["claim"]), r)
    pairs: dict[str, list[tuple[str, str, str, str]]] = {}
    unmatched = 0
    for row in _read_csv(audit / "audit-claims.csv"):
        if row["your_verdict"] not in ("correct", "incorrect"):
            continue
        claude = mine.get(_key(row["analysis_url"], row["kind"], row["claim"]))
        if claude is None:
            unmatched += 1
            continue
        note = notes.get(f"claim-{row['audit_id']}", "").lower()
        theirs = "not meaningful" if any(p in note for p in NOT_MEANINGFUL) else "meaningful"
        pairs.setdefault(row["kind"], []).append(
            (claude["verdict"], row["your_verdict"], claude["meaning"], theirs)
        )
    kinds = {}
    for kind, got in sorted(pairs.items()):
        both = [(c, t) for v, h, c, t in got if v == h == "correct"]
        kinds[kind] = {
            "pairs": len(got),
            "kappa": kappa([g[0] for g in got], [g[1] for g in got]),
            "meaning_agree": sum(c == t for c, t in both),
            "meaning_pairs": len(both),
        }
    every = [g for got in pairs.values() for g in got]
    overall = kappa([g[0] for g in every], [g[1] for g in every])
    return {
        "overall_kappa": overall,
        "gate": gate(overall, {k: v["kappa"] for k, v in kinds.items()}),
        "unmatched_answers": unmatched,
        "kinds": kinds,
    }


def _fens(folder: Path) -> list[str]:
    """Positions of an audit folder, in order."""
    return [fen_of(r["analysis_url"]) for r in _read_csv(folder / "audit-completeness.csv")]


def main(argv: Sequence[str] | None = None) -> int:
    """Label a round, write its audit sample, or score it. Returns the exit code."""
    p = argparse.ArgumentParser(prog="premove_ml.label_rounds", description=__doc__.split("\n")[0])
    p.add_argument("--auto-label", action="store_true", help="Label every finding of the source.")
    p.add_argument("--sample-audit", action="store_true", help="Write the audit sample folder.")
    p.add_argument("--score-round", action="store_true", help="Score Claude against the audit.")
    p.add_argument("--source", type=Path, default=AUDIT_DIR, help="Audit folder with positions.")
    p.add_argument("--out", type=Path, default=ROUND_DIR, help="Round folder.")
    p.add_argument("--audit", type=Path, help="Answered audit folder. Default: OUT/audit.")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--round", type=int, default=1, help="Round number. Every third audits 40%%.")
    args = p.parse_args(argv)
    labels_csv = args.out / "labels.csv"
    if args.auto_label:
        args.out.mkdir(parents=True, exist_ok=True)
        rows = auto_label(_fens(args.source))
        _write_csv(labels_csv, LABEL_FIELDS, rows)
        unsure = sum(r["confidence"] == "unsure" for r in rows)
        print(f"{len(rows)} labels, {unsure} unsure: {labels_csv}")
    if args.sample_audit:
        n = write_sample(_read_csv(labels_csv), args.out / "audit", args.seed, args.round)
        print(f"{n} items. Open them with premove_ml.audit_ui --dir {args.out / 'audit'}")
    if args.score_round:
        result = score(_read_csv(labels_csv), args.audit or args.out / "audit")
        _write_json(args.out / "score.json", result)
        print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
