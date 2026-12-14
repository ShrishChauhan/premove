"""STS agreement for the concept detectors, and the hand-label sheet (G5d).

The Strategic Test Suite (STS1 to STS15, by Dann Corbit and Swaminathan Natarajan) gives
positions by strategic theme, each with up to 10 moves scored out of 100. The v6 EPD comes
from fsmosca/STS-Rating (MIT). It stays in `ml/data/sts/v6/`, out of git.

A move "gains" a concept when the mover's count of it rises after the move. For three themes
the matching G5a detector is fixed before the run:
- STS2 Open Files and Diagonals: a rook on a file with no own pawn. G5e adds a bishop or
  queen on an open diagonal, so STS2 counts both.
- STS3 Knight Outposts: a knight on an own outpost. G5f adds a knight route: a move that
  brings the knight one move from an own outpost.
- STS14 7th Rank: a rook on the seventh.
- STS11 King Activity (G5k): the move is a king route, a king step nearer an entry square
  with queens off. STS11 has no count, so a move gains only by its kind.
Per theme: how often the best move gains the concept, how often the other legal moves do
(averaged per position), and the lift. Gate: best rate 40% or more and lift 3 or more.
Two exploratory themes have no gate: STS1 Undermining (new enemy weak pawns, and G5f
levers) and STS5 Bishop vs Knight (the mover keeps or wins the bishop pair).

`--sheet` writes 50 real-game positions with every detector finding in words, for Shrish to
mark right or wrong.

Usage:
    uv run --package premove-ml python -m premove_ml.sts_agreement
    uv run --package premove-ml python -m premove_ml.sts_agreement --sheet
"""

import argparse
import csv
import hashlib
import json
import re
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import chess

from premove_chess import concepts
from premove_chess.structures import structures
from premove_ml.paths import DATA_DIR

STS_DIR = DATA_DIR / "sts"
EPD = STS_DIR / "v6" / "STS1-STS15_LAN_v6.epd"
VERSION = "v1"
GATE_RATE = 0.40
GATE_LIFT = 3.0
SHEET_SIZE = 50
SHEET_MONTH = "2026-11"

Count = Callable[[chess.Board, chess.Color], int]


def _rook_files(board: chess.Board, color: chess.Color) -> int:
    return sum(r.color == color for r in concepts.rooks_on_open_files(board))


def _open_lines(board: chess.Board, color: chess.Color) -> int:
    diagonals = sum(d.color == color for d in concepts.open_diagonals(board))
    return _rook_files(board, color) + diagonals


def _knight_outposts(board: chess.Board, color: chess.Color) -> int:
    return sum(o.color == color and o.piece == chess.KNIGHT for o in concepts.outposts(board))


def _seventh(board: chess.Board, color: chess.Color) -> int:
    return sum(r.color == color for r in concepts.rooks_on_seventh(board))


def _enemy_weak_pawns(board: chess.Board, color: chess.Color) -> int:
    weak = (
        concepts.isolated_pawns(board)
        + concepts.doubled_pawns(board)
        + concepts.backward_pawns(board)
    )
    return len({p.square for p in weak if p.color != color})


def _bishop_pair(board: chess.Board, color: chess.Color) -> int:
    return int(color in concepts.bishop_pair(board))


def _no_count(board: chess.Board, color: chess.Color) -> int:
    return 0


GATED: dict[str, Count] = {
    "STS2": _open_lines,
    "STS3": _knight_outposts,
    "STS11": _no_count,
    "STS14": _seventh,
}
EXPLORATORY: dict[str, Count] = {"STS1": _enemy_weak_pawns, "STS5": _bishop_pair}
COUNTS = GATED | EXPLORATORY


@dataclass(frozen=True)
class StsPosition:
    """One STS position. `moves` are UCI, best first, with their `points`."""

    fen: str
    theme: str
    moves: tuple[str, ...]
    points: tuple[int, ...]

    @property
    def best(self) -> str:
        """The 100-point move."""
        return self.moves[0]


def theme_of(sts_id: str) -> str:
    """The suite name, such as STS2, from an id like `STS(v2.2) Open Files.004`."""
    found = re.match(r"STS\(v(\d+)\.", sts_id)
    if not found:
        raise ValueError(f"Not an STS id: {sts_id}")
    return f"STS{found.group(1)}"


def parse_line(line: str) -> StsPosition:
    """One EPD line: four FEN fields, then opcodes split by semicolons."""
    fields = line.split(" ", 4)
    fen = " ".join(fields[:4]) + " 0 1"
    ops = dict(re.findall(r'(\w+) "([^"]*)"', fields[4]))
    moves = tuple(ops["c9"].split())
    points = tuple(int(p) for p in ops["c8"].split())
    return StsPosition(fen, theme_of(ops["id"]), moves, points)


def _knight_route(board: chess.Board, move: chess.Move) -> bool:
    """The move is a knight route of the mover to an own outpost (G5f)."""
    if board.piece_type_at(move.from_square) != chess.KNIGHT:
        return False
    return any(
        (r.square, r.to, r.color) == (move.from_square, move.to_square, board.turn)
        for r in concepts.knight_routes(board)
    )


def _lever(board: chess.Board, move: chess.Move) -> bool:
    """The move is a lever of the mover (G5f)."""
    return any(
        (x.square, x.to, x.color) == (move.from_square, move.to_square, board.turn)
        for x in concepts.levers(board)
    )


def _king_route(board: chess.Board, move: chess.Move) -> bool:
    """The move is a king route of the mover (G5k)."""
    if board.piece_type_at(move.from_square) != chess.KING:
        return False
    return any(
        (r.square, r.to, r.color) == (move.from_square, move.to_square, board.turn)
        for r in concepts.king_routes(board)
    )


MOVE_GAINS: dict[str, Callable[[chess.Board, chess.Move], bool]] = {
    "STS1": _lever,
    "STS3": _knight_route,
    "STS11": _king_route,
}
"""Themes where a move also gains by its kind, not only by a count that rises."""


def gains(board: chess.Board, uci: str, theme: str) -> bool:
    """True when the mover's count of the theme's concept rises after `uci`, or the move gains.

    STS3 also counts knight routes and STS1 counts levers (G5f). STS11 counts king routes (G5k).
    """
    move_gain = MOVE_GAINS.get(theme)
    if move_gain and move_gain(board, chess.Move.from_uci(uci)):
        return True
    count = COUNTS[theme]
    color = board.turn
    before = count(board, color)
    after = board.copy(stack=False)
    after.push_uci(uci)
    return count(after, color) > before


def position_row(p: StsPosition) -> dict[str, Any]:
    """The best move's gain and the other legal moves' gain rate for one position."""
    board = chess.Board(p.fen)
    others = [m.uci() for m in board.legal_moves if m.uci() != p.best]
    rate = sum(gains(board, m, p.theme) for m in others) / len(others) if others else 0.0
    return {"theme": p.theme, "best": gains(board, p.best, p.theme), "others": rate}


def theme_rates(rows: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """Per theme: positions, best-move gain rate, other-move gain rate, lift, gate."""
    out: dict[str, dict[str, Any]] = {}
    for theme in sorted({r["theme"] for r in rows}):
        mine = [r for r in rows if r["theme"] == theme]
        best = sum(r["best"] for r in mine) / len(mine)
        other = sum(r["others"] for r in mine) / len(mine)
        lift = best / other if other else None
        row: dict[str, Any] = {
            "positions": len(mine),
            "best_rate": round(best, 4),
            "other_rate": round(other, 4),
            "lift": round(lift, 2) if lift is not None else None,
        }
        if theme in GATED:
            row["gate"] = best >= GATE_RATE and lift is not None and lift >= GATE_LIFT
        out[theme] = row
    return out


def findings(board: chess.Board) -> list[tuple[str, str]]:
    """Every detector finding on the board: its kind and one plain sentence."""

    def side(color: chess.Color) -> str:
        return "White" if color == chess.WHITE else "Black"

    def sq(square: chess.Square) -> str:
        return chess.square_name(square)

    def files(f: int) -> str:
        return chess.FILE_NAMES[f]

    out = [
        ("isolated", f"{side(p.color)} isolated pawn {sq(p.square)}")
        for p in concepts.isolated_pawns(board)
    ]
    out += [
        ("doubled", f"{side(p.color)} doubled pawn {sq(p.square)}")
        for p in concepts.doubled_pawns(board)
    ]
    out += [
        ("passed", f"{side(p.color)} passed pawn {sq(p.square)}")
        for p in concepts.passed_pawns(board)
    ]
    out += [
        ("backward", f"{side(p.color)} backward pawn {sq(p.square)}")
        for p in concepts.backward_pawns(board)
    ]
    out += [
        ("open_file", f"{side(f.color)} open file {files(f.file)}")
        for f in concepts.usable_open_files(board)
    ]
    out += [
        ("half_open_file", f"{side(h.color)} half-open file {files(h.file)}")
        for h in concepts.usable_half_open_files(board)
    ]
    out += [("hole", f"{side(h.color)} hole {sq(h.square)}") for h in concepts.holes(board)]
    for o in concepts.outposts(board):
        held = f" with its {chess.piece_name(o.piece)}" if o.piece else ""
        rim = " on the rim" if o.rim else ""
        out.append(("outpost", f"{side(o.color)} outpost {sq(o.square)}{held}{rim}"))
    for d in concepts.open_diagonals(board):
        line = concepts.diagonal_squares(d.square, d.rising)
        ends = f"{sq(line[0])}-{sq(line[-1])}"
        piece = chess.piece_name(board.piece_type_at(d.square) or chess.BISHOP)
        out.append(("diagonal", f"{side(d.color)} {piece} {sq(d.square)} on open diagonal {ends}"))
    out += [
        (
            "route",
            f"{side(r.color)} knight route {sq(r.square)}-{sq(r.to)} to outpost {sq(r.target)}",
        )
        for r in concepts.knight_routes(board)
    ]
    out += [
        ("lever", f"{side(x.color)} lever {sq(x.square)}-{sq(x.to)}")
        for x in concepts.levers(board)
    ]
    out += [
        (
            "king_route",
            f"{side(r.color)} king route {sq(r.square)}-{sq(r.to)} to entry {sq(r.target)}",
        )
        for r in concepts.king_routes(board)
    ]
    out += [("bishop_pair", f"{side(c)} bishop pair") for c in concepts.bishop_pair(board)]
    out += [
        ("seventh", f"{side(r.color)} rook on the seventh {sq(r.square)}")
        for r in concepts.rooks_on_seventh(board)
    ]
    for r in concepts.rooks_on_open_files(board):
        kind = "open" if r.open else "half-open"
        out.append(("rook_file", f"{side(r.color)} rook on {kind} file {sq(r.square)}"))
    out += [("structure", f"{side(s.color)} structure: {s.kind}") for s in structures(board)]
    return out


def describe(board: chess.Board) -> list[str]:
    """Every detector finding on the board, one plain sentence each."""
    return [text for _, text in findings(board)]


def sheet_rows(fens: Sequence[str]) -> list[dict[str, str]]:
    """One row per position: the findings, numbered, and two columns for Shrish."""
    rows = []
    for n, fen in enumerate(fens, 1):
        board = chess.Board(fen)
        link = "https://lichess.org/editor/" + fen.split(" ")[0] + "_" + fen.split(" ")[1]
        found = describe(board) or ["(no finding)"]
        rows.append(
            {
                "position": str(n),
                "to move": "White" if board.turn == chess.WHITE else "Black",
                "board": link,
                "findings": "; ".join(f"{i}. {f}" for i, f in enumerate(found, 1)),
                "wrong findings (numbers)": "",
                "missed concepts": "",
                "fen": fen,
            }
        )
    return rows


AUDIT_DIR = STS_DIR / f"label-audit-{VERSION}"
PER_KIND = 15
AUDIT_LABELS = {
    "claim_title": "Check one detector finding",
    "answer_title": "Check one whole position",
    "sentence": "Position",
    "claim": "Finding",
    "answer_sentences": "Every finding in this position",
    "answer_claims": "",
    "ask_claim": "Is this finding true on the board?",
    "ask_answer": "How many concepts on this board did the list miss? Name them in the note.",
}
CLAIM_FIELDS = ["audit_id", "kind", "move", "analysis_url", "sentence", "claim", "your_verdict"]
ANSWER_FIELDS = ["answer_id", "move", "analysis_url", "sentences", "claims", "missed_claims"]


def _analysis(fen: str) -> str:
    return "https://lichess.org/analysis/" + fen.replace(" ", "_")


def _read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _write_csv(path: Path, fields: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_audit(fens: Sequence[str], folder: Path, per_kind: int = PER_KIND) -> None:
    """An audit folder for `premove_ml.audit_ui`: sampled findings, then whole positions.

    Up to `per_kind` findings of each kind, in md5 order so they spread over positions. Each
    position also asks how many concepts the list missed. A rebuild keeps given answers.
    """
    folder.mkdir(parents=True, exist_ok=True)
    old = {r["audit_id"]: r["your_verdict"] for r in _read_csv(folder / "audit-claims.csv")}
    old_missed = {
        r["answer_id"]: r["missed_claims"] for r in _read_csv(folder / "audit-completeness.csv")
    }
    pool: dict[str, list[tuple[str, dict[str, str]]]] = {}
    answers = []
    for n, fen in enumerate(fens, 1):
        board = chess.Board(fen)
        to_move = "White" if board.turn == chess.WHITE else "Black"
        found = findings(board)
        for kind, text in found:
            audit_id = hashlib.md5(f"{fen}|{text}".encode()).hexdigest()[:10]
            row = {
                "audit_id": audit_id,
                "kind": kind,
                "move": "",
                "analysis_url": _analysis(fen),
                "sentence": f"Position {n}, {to_move} to move",
                "claim": text,
                "your_verdict": old.get(audit_id, ""),
            }
            pool.setdefault(kind, []).append((audit_id, row))
        answers.append(
            {
                "answer_id": str(n),
                "move": "",
                "analysis_url": _analysis(fen),
                "sentences": "; ".join(t for _, t in found) or "(no finding)",
                "claims": "",
                "missed_claims": old_missed.get(str(n), ""),
            }
        )
    claims = [row for kind in sorted(pool) for _, row in sorted(pool[kind])[:per_kind]]
    _write_csv(folder / "audit-claims.csv", CLAIM_FIELDS, claims)
    _write_csv(folder / "audit-completeness.csv", ANSWER_FIELDS, answers)
    (folder / "audit-labels.json").write_text(
        json.dumps(AUDIT_LABELS, indent=2) + "\n", "utf-8", newline="\n"
    )


def score_audit(folder: Path) -> dict[str, Any]:
    """Precision per detector kind, and missed concepts per position, from the audit."""
    kinds: dict[str, dict[str, Any]] = {}
    for row in _read_csv(folder / "audit-claims.csv"):
        if row["your_verdict"] not in ("correct", "incorrect"):
            continue
        k = kinds.setdefault(row["kind"], {"labelled": 0, "correct": 0})
        k["labelled"] += 1
        k["correct"] += row["your_verdict"] == "correct"
    for k in kinds.values():
        k["precision"] = round(k["correct"] / k["labelled"], 3)
    missed = [
        int(r["missed_claims"])
        for r in _read_csv(folder / "audit-completeness.csv")
        if r["missed_claims"].isdigit()
    ]
    notes_path = folder / "audit-notes.json"
    return {
        "kinds": dict(sorted(kinds.items())),
        "positions_scored": len(missed),
        "missed_per_position": round(sum(missed) / len(missed), 2) if missed else None,
        "notes": json.loads(notes_path.read_text("utf-8")) if notes_path.exists() else {},
    }


def _sheet_fens(month: str = SHEET_MONTH, dump: Path | None = None) -> list[str]:
    import duckdb

    folder = dump or DATA_DIR / "dumps" / "positions-v2"
    source = (folder / month / "*.parquet").as_posix()
    con = duckdb.connect()
    try:
        rows = con.sql(
            f"""SELECT game_id, ply, fen_before FROM read_parquet('{source}')
                WHERE speed = 'rapid' AND ply >= 16 AND hash(game_id) % 50 = 0
                ORDER BY md5(game_id || ':' || ply) LIMIT 2000"""
        ).fetchall()
    finally:
        con.close()
    fens: list[str] = []
    games: set[str] = set()
    for game_id, _, fen in rows:
        if game_id in games:
            continue
        games.add(game_id)
        fens.append(fen)
        if len(fens) == SHEET_SIZE:
            break
    return fens


def main(argv: Sequence[str] | None = None) -> int:
    """Run the STS agreement check, or write the label sheet. Returns the exit code."""
    p = argparse.ArgumentParser(prog="premove_ml.sts_agreement", description=__doc__.split("\n")[0])
    p.add_argument("--sheet", action="store_true", help="Write the 50-position label sheet.")
    p.add_argument("--audit", action="store_true", help="Write the label folder for audit_ui.")
    p.add_argument("--score-audit", action="store_true", help="Score the labelled folder.")
    args = p.parse_args(argv)
    if args.audit:
        write_audit(_sheet_fens(), AUDIT_DIR)
        print(f"Label folder: {AUDIT_DIR}")
        print(
            f"Open it: uv run --package premove-ml python -m premove_ml.audit_ui --dir {AUDIT_DIR}"
        )
        return 0
    if args.score_audit:
        result = score_audit(AUDIT_DIR)
        out = STS_DIR / f"label-score-{VERSION}.json"
        out.write_text(json.dumps(result, indent=2) + "\n", "utf-8", newline="\n")
        print(json.dumps(result, indent=1))
        return 0
    if args.sheet:
        rows = sheet_rows(_sheet_fens())
        path = STS_DIR / f"label-sheet-{VERSION}.csv"
        with path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        print(f"{len(rows)} positions: {path}")
        return 0
    lines = [ln for ln in EPD.read_text("utf-8").splitlines() if ln.strip()]
    positions = [parse_line(ln) for ln in lines]
    rows = [position_row(x) for x in positions if x.theme in COUNTS]
    report = {
        "version": VERSION,
        "epd": EPD.name,
        "epd_sha256": hashlib.sha256(EPD.read_bytes()).hexdigest(),
        "positions": len(positions),
        "gate": {"best_rate": GATE_RATE, "lift": GATE_LIFT},
        "themes": theme_rates(rows),
    }
    path = STS_DIR / f"agreement-{VERSION}.json"
    path.write_text(json.dumps(report, indent=2) + "\n", "utf-8", newline="\n")
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
