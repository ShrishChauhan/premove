"""Contrasting pairs of concept positions, picked offline, with a labelled check (G5h).

Plan: `plans/g5h-contrast-pairs.md`, from `plans/research-c1-contrasting-cases.md`. Round 2
adds the quiet filter (`plans/g5h2-quiet-pairs.md`). G5i adds safe reach as an option
(`plans/g5i-safe-reach.md`). Its gate failed, so the picker keeps plain reach.
Position A holds a concept that matters. Position B holds the same kind of concept, and it
does not matter. The split uses the label-round meaning pass and concept reach (G5f), not the
G5g relevance probe, whose gate failed. No engine runs here.

Usage:
    uv run --package premove-ml python -m premove_ml.contrast_pairs --build --dump <dumps/positions-v2>
    uv run --package premove-ml python -m premove_ml.contrast_pairs --sample-audit
    uv run --package premove-ml python -m premove_ml.audit_ui --dir ml/data/contrast-pairs-v2/audit
"""

import argparse
import json
import random
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import chess

from premove_chess import concepts
from premove_ml.audit_ui import HIDDEN
from premove_ml.label_rounds import SPACE, meaning, rule_findings, sample, sparse
from premove_ml.paths import DATA_DIR
from premove_ml.sts_agreement import SHEET_MONTH, _analysis, _read_csv, _write_csv

OUT_DIR = DATA_DIR / "contrast-pairs-v2"
REVIEW = "review.json"
"""Claude's reading of each pair's boards, kept in the output folder."""
DUMP_DIR = DATA_DIR / "dumps" / "positions-v2"
KINDS = ("hole", "outpost", "half_open_file", "open_file", "isolated", "backward")
NAMES = {
    "hole": "hole",
    "outpost": "outpost",
    "half_open_file": "half-open file",
    "open_file": "open file",
    "isolated": "isolated pawn",
    "backward": "backward pawn",
}
VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
MATERIAL_GAP, BAND, REACH_A = 3, 400, 2
TOTAL, ROWS, SEED = 30, 3000, 1
LEVEL_CP = 150
QUIET_CHECKS = ("check", "capture", "pawn", "king", "eval")
GATE_CLEAR = 0.85
CHOICES = ["1", "2", "unclear"]
PAIR_FIELDS = ["id", "kind", "band", "a_position", "a_fen", "a_text", "a_reach", "a_line"]
PAIR_FIELDS += ["b_fen", "b_text", "b_reach", "b_line", "claude", "reason", "confidence"]
CLAIM_FIELDS = ["audit_id", "kind", "move", "analysis_url", "analysis_url_b", "sentence"]
CLAIM_FIELDS += ["claim", "your_verdict"]
LABELS = {
    "claim_title": "Contrasting pair",
    "sentence": "Findings",
    "claim": "Question",
    "ask_claim": "Pick the position where it matters, or unclear.",
    "verdicts": CHOICES,
}


@dataclass(frozen=True)
class Candidate:
    """One concept on one board, its reach, its grade (A, B or empty) and its line."""

    fen: str
    kind: str
    text: str
    reach: int | None
    grade: str
    line: str


@dataclass(frozen=True)
class Pair:
    """Position A (matters) and B (does not). `a_first` shows A as position 1."""

    id: int
    kind: str
    a: Candidate
    b: Candidate
    band: int
    a_first: bool


def material(board: chess.Board) -> int:
    """Piece values of both sides, kings out."""
    return sum(VALUES.get(p.piece_type, 0) for p in board.piece_map().values())


def _queens(board: chess.Board) -> bool:
    return bool(
        board.pieces_mask(chess.QUEEN, chess.WHITE) | board.pieces_mask(chess.QUEEN, chess.BLACK)
    )


def balanced(board: chess.Board) -> bool:
    """Neither side is more than 2 points up. A board with a big material edge is about that."""
    side = [
        sum(VALUES.get(p.piece_type, 0) for p in board.piece_map().values() if p.color == c)
        for c in chess.COLORS
    ]
    return abs(side[0] - side[1]) <= MATERIAL_GAP - 1


def same_material(a: chess.Board, b: chess.Board) -> bool:
    """Within 3 points, and queens on in both or off in both."""
    return abs(material(a) - material(b)) <= MATERIAL_GAP and _queens(a) == _queens(b)


def _hangs(board: chess.Board, square: chess.Square, color: chess.Color) -> bool:
    """Attacked and undefended, or attacked by a cheaper piece. A simple stand-in for SEE."""
    attackers = board.attackers(not color, square)
    if not attackers:
        return False
    if not board.attackers(color, square):
        return True
    cheapest = min(VALUES.get(board.piece_type_at(s) or chess.KING, 99) for s in attackers)
    return cheapest < VALUES[board.piece_type_at(square) or chess.PAWN]


def _king_attacked(board: chess.Board, color: chess.Color) -> bool:
    """The enemy queen plus one enemy knight, bishop or rook attack the king's zone."""
    king = board.king(color)
    if king is None:
        return False
    zone = chess.SquareSet(chess.BB_KING_ATTACKS[king] | chess.BB_SQUARES[king])
    enemy = not color
    hitters = {s for z in zone for s in board.attackers(enemy, z)}
    types = [board.piece_type_at(s) for s in hitters]
    return chess.QUEEN in types and any(
        t in (chess.KNIGHT, chess.BISHOP, chess.ROOK) for t in types
    )


def quiet(board: chess.Board, cp: int | None, mate: int | None) -> str:
    """The first failing quiet check, or an empty string when the board is quiet.

    check: the side to move is in check. capture: a piece of either side hangs (`_hangs`).
    pawn: a pawn stands on its 6th or 7th rank. king: `_king_attacked` for either king.
    eval: the stored eval is a mate, missing, or more than 150 cp from level.
    """
    if board.is_check():
        return "check"
    pieces = board.piece_map()
    if any(_hangs(board, s, p.color) for s, p in pieces.items() if p.piece_type != chess.KING):
        return "capture"
    far = (chess.BB_RANK_6 | chess.BB_RANK_7) & board.pieces_mask(chess.PAWN, chess.WHITE)
    far |= (chess.BB_RANK_3 | chess.BB_RANK_2) & board.pieces_mask(chess.PAWN, chess.BLACK)
    if far:
        return "pawn"
    if any(_king_attacked(board, c) for c in chess.COLORS):
        return "king"
    if mate is not None or cp is None or abs(cp) > LEVEL_CP:
        return "eval"
    return ""


def band(white_elo: int, black_elo: int) -> int:
    """The mean rating in 400-point bands."""
    return (white_elo + black_elo) // 2 // BAND


def _side(color: chess.Color) -> str:
    return "White" if color else "Black"


def _moves(n: int) -> str:
    return "1 move" if n == 1 else f"{n} moves"


def _why(kind: str, color: chess.Color, reach: int | None) -> str:
    """The reach half of a line, from the side that uses the concept."""
    side, enemy = _side(color), _side(not color)
    if kind in ("open_file", "half_open_file"):
        if reach is None:
            return f"No {side} rook or queen reaches the file within 3 moves."
        if reach == 0:
            return f"A {side} rook or queen stands on the file."
        return f"A {side} rook or queen reaches the file in {_moves(reach)}."
    if kind in ("isolated", "backward"):
        if reach is None:
            return f"No {enemy} piece reaches the pawn within 3 moves."
        return f"A {enemy} piece can reach the pawn in {_moves(reach)}."
    user = enemy if kind == "hole" else side
    if reach is None:
        return f"No {user} knight or bishop gets there within 3 moves."
    if reach == 0:
        return f"A {user} knight or bishop stands there."
    return f"{user} can bring a knight or bishop there in {_moves(reach)}."


def grade(board: chess.Board, kind: str, text: str, reach: int | None) -> tuple[str, str]:
    """A, B or empty, and the engine-free line that says why."""
    sense, borderline = meaning(board, kind, text)
    if borderline:
        return "", ""
    color = text.startswith("White")
    files = kind in ("open_file", "half_open_file")
    if files and reach is None:
        # A king, rook or queen on the file makes it matter whoever reaches it (review round 2).
        file = chess.FILE_NAMES.index(text.split()[-1])
        heavy = board.kings | board.rooks | board.queens
        if heavy & chess.BB_FILES[file]:
            return "", ""
        return "B", f"{text} does not matter here. {_why(kind, color, reach)}"
    if sense == "not meaningful" and files:
        return "", ""  # Rooks still use files in a sparse endgame. Only an unreached file is a B.
    if sense == "not meaningful":
        if kind in SPACE and sparse(board):
            why = "Few pawns are left. In such an endgame squares and files count for little."
        else:
            why = "It is on the rim, where a knight does little."
        return "B", f"{text} does not matter here. {why}"
    if reach is None:
        if kind in ("hole", "outpost") and board.piece_at(chess.parse_square(text.split()[2])):
            return "", ""  # A piece on the square uses it anyway.
        return "B", f"{text} does not matter here. {_why(kind, color, reach)}"
    if reach <= REACH_A:
        return "A", f"{text} matters. {_why(kind, color, reach)}"
    return "", ""


def _pawn_reach(
    board: chess.Board, color: chess.Color, square: chess.Square, safe: bool = False
) -> int | None:
    """Fewest moves for an enemy piece to land on a pawn, up to 3. Pawns do not count.

    Knights and bishops as `square_reach` counts them, rooks and queens by the same route
    rule, and the king by plain distance. `safe` (G5i) uses safe reach, and the king only
    takes a pawn the other side does not defend.
    """
    enemy, target = not color, chess.BB_SQUARES[square]
    heavy = board.pieces(chess.ROOK, enemy) | board.pieces(chess.QUEEN, enemy)
    values = [concepts.square_reach(board, enemy, square, safe)]
    values += [
        concepts._piece_reach(board, s, board.piece_type_at(s) or chess.ROOK, enemy, target, safe)
        for s in heavy
    ]
    king = board.king(enemy)
    near = king is not None and chess.square_distance(king, square) <= concepts.REACH_CAP
    if king is not None and near and (not safe or concepts._arrives_safely(board, king, square)):
        values.append(chess.square_distance(king, square))
    known = [v for v in values if v is not None]
    return min(known) if known else None


def _found(board: chess.Board, safe: bool = False) -> list[tuple[str, str, int | None]]:
    """Every concept of the six kinds as (kind, text, reach). Raw lists, reach not applied.

    `safe` gives safe reach (G5i). Its gate failed, so the picker keeps plain reach.
    """
    sq, f = chess.square_name, chess.FILE_NAMES
    out: list[tuple[str, str, int | None]] = []
    for h in concepts.holes(board):
        reach = concepts.square_reach(board, not h.color, h.square, safe)
        out.append(("hole", f"{_side(h.color)} hole {sq(h.square)}", reach))
    for o in concepts.outposts(board):
        held = f" with its {chess.piece_name(o.piece)}" if o.piece else ""
        rim = " on the rim" if o.rim else ""
        text = f"{_side(o.color)} outpost {sq(o.square)}{held}{rim}"
        out.append(("outpost", text, concepts.square_reach(board, o.color, o.square, safe)))
    for half in concepts.half_open_files(board):
        text = f"{_side(half.color)} half-open file {f[half.file]}"
        reach = concepts.file_reach(board, half.color, half.file, safe)
        out.append(("half_open_file", text, reach))
    for file in concepts.open_files(board):
        for color in chess.COLORS[::-1]:
            text = f"{_side(color)} open file {f[file]}"
            out.append(("open_file", text, concepts.file_reach(board, color, file, safe)))
    for kind, pawns in (
        ("isolated", concepts.isolated_pawns(board)),
        ("backward", concepts.backward_pawns(board)),
    ):
        for p in pawns:
            text = f"{_side(p.color)} {NAMES[kind]} {sq(p.square)}"
            out.append((kind, text, _pawn_reach(board, p.color, p.square, safe)))
    return out


def candidates(board: chess.Board) -> list[Candidate]:
    """Every concept of the six kinds on the board, graded."""
    fen = board.fen()
    return [
        Candidate(fen, kind, text, reach, *grade(board, kind, text, reach))
        for kind, text, reach in _found(board)
    ]


def pick(
    pool: Mapping[str, tuple[int, Sequence[Candidate]]], seed: int = SEED, total: int = TOTAL
) -> list[Pair]:
    """Pairs by kind in turn, one per kind per round, until `total` or no kind can add one.

    `pool` maps a FEN to its rating band and candidates. A B board holds only B findings of
    the kind. Material and band match, and both boards are balanced. Each position enters one
    pair at most.
    """
    rng = random.Random(seed)
    boards = {fen: chess.Board(fen) for fen in pool}
    fens = sorted(fen for fen in pool if balanced(boards[fen]))
    a_list: dict[str, list[Candidate]] = {}
    b_list: dict[str, list[Candidate]] = {}
    for kind in KINDS:
        a_list[kind], b_list[kind] = [], []
        for fen in fens:
            mine = [c for c in pool[fen][1] if c.kind == kind]
            a_list[kind] += [c for c in mine if c.grade == "A"][:1]
            if mine and all(c.grade == "B" for c in mine):
                b_list[kind].append(mine[0])
        rng.shuffle(a_list[kind])
        rng.shuffle(b_list[kind])
    used: set[str] = set()
    pairs: list[Pair] = []
    grew = True
    while grew and len(pairs) < total:
        grew = False
        for kind in KINDS:
            found = _match(kind, a_list[kind], b_list[kind], used, pool, boards)
            if found is None or len(pairs) >= total:
                continue
            a, b = found
            used |= {a.fen, b.fen}
            pairs.append(Pair(len(pairs) + 1, kind, a, b, pool[a.fen][0], rng.random() < 0.5))
            grew = True
    return pairs


def _match(
    kind: str,
    a_list: Sequence[Candidate],
    b_list: Sequence[Candidate],
    used: set[str],
    pool: Mapping[str, tuple[int, Sequence[Candidate]]],
    boards: Mapping[str, chess.Board],
) -> tuple[Candidate, Candidate] | None:
    for a in a_list:
        if a.fen in used:
            continue
        for b in b_list:
            if b.fen in used or b.fen == a.fen or pool[b.fen][0] != pool[a.fen][0]:
                continue
            if same_material(boards[a.fen], boards[b.fen]):
                return a, b
    return None


def _pass_one(c: Candidate) -> bool:
    """python-chess only. File kinds check the pawns on the file, since pass 1 adds reach."""
    board = chess.Board(c.fen)
    if c.kind not in ("open_file", "half_open_file"):
        return (c.kind, c.text) in rule_findings(board)
    color, file = c.text.startswith("White"), chess.FILE_NAMES.index(c.text.split()[-1])
    own = board.pieces_mask(chess.PAWN, color) & chess.BB_FILES[file]
    enemy = board.pieces_mask(chess.PAWN, not color) & chess.BB_FILES[file]
    return not own and (bool(enemy) == (c.kind == "half_open_file"))


def claude_label(p: Pair) -> tuple[str, str]:
    """Clear when pass 1 confirms both findings and pass 2 is sure on both boards."""
    for name, c in (("A", p.a), ("B", p.b)):
        if not _pass_one(c):
            return "unclear", f"pass 1 does not find {c.text} on board {name}"
        if meaning(chess.Board(c.fen), c.kind, c.text)[1]:
            return "unclear", f"pass 2 is borderline on board {name}"
    return "clear", ""


def _rows(
    pairs: Sequence[Pair], review: Mapping[str, str]
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    out, claims = [], []
    for p in pairs:
        label, reason = claude_label(p)
        if str(p.id) in review:
            label, _, note = review[str(p.id)].partition(":")
            reason = f"[Claude] {note.strip()}"
        one, two = (p.a, p.b) if p.a_first else (p.b, p.a)
        row = {"id": str(p.id), "kind": p.kind, "band": str(p.band)}
        row["a_position"] = "1" if p.a_first else "2"
        for tag, c in (("a", p.a), ("b", p.b)):
            row |= {f"{tag}_fen": c.fen, f"{tag}_text": c.text, f"{tag}_line": c.line}
            row[f"{tag}_reach"] = "" if c.reach is None else str(c.reach)
        row |= {"claude": label, "reason": reason}
        row["confidence"] = "sure" if label == "clear" else "unsure"
        row["hidden"] = (
            f"Claude: position {row['a_position']} matters, {label}"
            + (f" ({reason})" if reason else "")
            + f". 1: {one.line} 2: {two.line}"
        )
        out.append(row)
        claims.append(
            {
                "audit_id": str(p.id),
                "kind": p.kind,
                "move": "",
                "analysis_url": _analysis(one.fen),
                "analysis_url_b": _analysis(two.fen),
                "sentence": f"Position 1: {one.text}. Position 2: {two.text}.",
                "claim": f"In which position does the {NAMES[p.kind]} matter?",
                "your_verdict": "",
            }
        )
    return out, claims


def _write_audit(folder: Path, claims: Sequence[dict[str, str]], hidden: dict[str, str]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    _write_csv(folder / "audit-claims.csv", CLAIM_FIELDS, list(claims))
    _write_csv(folder / "audit-completeness.csv", ["answer_id", "move", "analysis_url"], [])
    _write_json(folder / HIDDEN, hidden)
    _write_json(folder / "audit-labels.json", LABELS)


def write_folder(pairs: Sequence[Pair], folder: Path, review: Mapping[str, str] = {}) -> None:
    """`pairs.csv` and an `audit_ui` folder with every pair. Claude's label stays hidden.

    `review` holds Claude's board reading by pair id, as "clear: note" or "unclear: note".
    It overrides the code label.
    """
    rows, claims = _rows(pairs, review)
    hidden = {f"claim-{r['id']}": r.pop("hidden") for r in rows}
    _write_audit(folder, claims, hidden)
    _write_csv(folder / "pairs.csv", PAIR_FIELDS, rows)


def write_sample(rows: Sequence[Mapping[str, str]], source: Path, folder: Path, seed: int) -> int:
    """The label-round sample of `source` as an `audit_ui` folder. Returns the item count."""
    picked = {r["id"] for r in sample(rows, seed)}
    claims = [c for c in _read_csv(source / "audit-claims.csv") if c["audit_id"] in picked]
    every = json.loads((source / HIDDEN).read_text("utf-8"))
    _write_audit(folder, claims, {f"claim-{i}": every[f"claim-{i}"] for i in sorted(picked)})
    return len(claims)


def score(rows: Sequence[Mapping[str, str]], audit: Path) -> dict[str, Any]:
    """Shrish against Claude: his pick of the A position counts as clear."""
    mine = {r["id"]: r for r in rows}
    answered = agree = picked_a = 0
    for c in _read_csv(audit / "audit-claims.csv"):
        if c["your_verdict"] not in CHOICES or c["audit_id"] not in mine:
            continue
        r = mine[c["audit_id"]]
        answered += 1
        hit = c["your_verdict"] == r["a_position"]
        picked_a += hit
        agree += hit == (r["claude"] == "clear")
    rate = round(agree / answered, 3) if answered else None
    return {"answered": answered, "agree": agree, "picked_a": picked_a, "rate": rate}


def _write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, indent=2) + "\n", "utf-8", newline="\n")


def load_positions(
    dump: Path, month: str, limit: int
) -> list[tuple[str, int, int | None, int | None]]:
    """FEN, rating band and stored eval (cp, mate) of dump positions.

    Rapid, ply 16 on, one per game, md5 order.
    """
    import duckdb

    source = (dump / month / "*.parquet").as_posix()
    con = duckdb.connect(config={"threads": 2, "memory_limit": "1GB"})
    try:
        rows = con.sql(
            f"""SELECT game_id, fen_before, mover_elo, opp_elo, eval_before_cp,
                eval_before_mate FROM read_parquet('{source}')
                WHERE speed = 'rapid' AND ply >= 16 AND hash(game_id) % 50 = 0
                AND mover_elo IS NOT NULL AND opp_elo IS NOT NULL
                ORDER BY md5(game_id || ':' || ply) LIMIT {int(limit)}"""
        ).fetchall()
    finally:
        con.close()
    out, games = [], set()
    for game_id, fen, mover, opp, cp, mate in rows:
        if game_id not in games:
            games.add(game_id)
            out.append((fen, band(mover, opp), cp, mate))
    return out


def main(argv: Sequence[str] | None = None) -> int:
    """Build the pairs, write the audit sample, or score it. Returns the exit code."""
    p = argparse.ArgumentParser(
        prog="premove_ml.contrast_pairs", description=__doc__.split("\n")[0]
    )
    p.add_argument("--build", action="store_true", help="Pick the pairs and label them.")
    p.add_argument("--sample-audit", action="store_true", help="Write Shrish's sample folder.")
    p.add_argument("--score", action="store_true", help="Score Shrish's sample against Claude.")
    p.add_argument("--dump", type=Path, default=DUMP_DIR, help="positions-v2 dump folder.")
    p.add_argument("--month", default=SHEET_MONTH)
    p.add_argument("--limit", type=int, default=ROWS, help="Dump rows to read.")
    p.add_argument("--out", type=Path, default=OUT_DIR)
    p.add_argument("--seed", type=int, default=SEED)
    args = p.parse_args(argv)
    if args.build:
        positions = load_positions(args.dump, args.month, args.limit)
        dropped = dict.fromkeys(QUIET_CHECKS, 0)
        pool = {}
        for fen, b, cp, mate in positions:
            board = chess.Board(fen)
            if why := quiet(board, cp, mate):
                dropped[why] += 1
            else:
                pool[fen] = (b, candidates(board))
        pairs = pick(pool, args.seed)
        path = args.out / REVIEW
        review = json.loads(path.read_text("utf-8")) if path.exists() else {}
        write_folder(pairs, args.out, review)
        rows = _read_csv(args.out / "pairs.csv")
        clear = sum(r["claude"] == "clear" for r in rows)
        kinds = {k: sum(r["kind"] == k for r in rows) for k in KINDS}
        result = {"positions": len(positions), "dropped": dropped, "quiet": len(pool)}
        result |= {"pairs": len(rows), "clear": clear, "kinds": kinds}
        result["gate"] = bool(rows) and len(rows) == TOTAL and clear / len(rows) >= GATE_CLEAR
        _write_json(args.out / "summary.json", result)
        print(json.dumps(result))
    if args.sample_audit:
        rows = _read_csv(args.out / "pairs.csv")
        n = write_sample(rows, args.out, args.out / "audit", args.seed)
        print(f"{n} items. Open them with premove_ml.audit_ui --dir {args.out / 'audit'}")
    if args.score:
        print(json.dumps(score(_read_csv(args.out / "pairs.csv"), args.out / "audit")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
