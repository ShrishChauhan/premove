"""STS agreement for the concept detectors, and the hand-label sheet (G5d).

The Strategic Test Suite (STS1 to STS15, by Dann Corbit and Swaminathan Natarajan) gives
positions by strategic theme, each with up to 10 moves scored out of 100. The v6 EPD comes
from fsmosca/STS-Rating (MIT). It stays in `ml/data/sts/v6/`, out of git.

A move "gains" a concept when the mover's count of it rises after the move. For three themes
the matching G5a detector is fixed before the run:
- STS2 Open Files and Diagonals: a rook on a file with no own pawn.
- STS3 Knight Outposts: a knight on an own outpost.
- STS14 7th Rank: a rook on the seventh.
Per theme: how often the best move gains the concept, how often the other legal moves do
(averaged per position), and the lift. Gate: best rate 40% or more and lift 3 or more.
Two exploratory themes have no gate: STS1 Undermining (new enemy weak pawns) and STS5
Bishop vs Knight (the mover keeps or wins the bishop pair).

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


GATED: dict[str, Count] = {"STS2": _rook_files, "STS3": _knight_outposts, "STS14": _seventh}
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


def gains(board: chess.Board, uci: str, theme: str) -> bool:
    """True when the mover's count of the theme's concept rises after `uci`."""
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


def describe(board: chess.Board) -> list[str]:
    """Every detector finding on the board, one plain sentence each."""

    def side(color: chess.Color) -> str:
        return "White" if color == chess.WHITE else "Black"

    def name(square: chess.Square) -> str:
        return chess.square_name(square)

    out = [
        f"{side(p.color)} isolated pawn {name(p.square)}" for p in concepts.isolated_pawns(board)
    ]
    out += [f"{side(p.color)} doubled pawn {name(p.square)}" for p in concepts.doubled_pawns(board)]
    out += [f"{side(p.color)} passed pawn {name(p.square)}" for p in concepts.passed_pawns(board)]
    out += [
        f"{side(p.color)} backward pawn {name(p.square)}" for p in concepts.backward_pawns(board)
    ]
    out += [f"open file {chess.FILE_NAMES[f]}" for f in concepts.open_files(board)]
    out += [
        f"{side(h.color)} half-open file {chess.FILE_NAMES[h.file]}"
        for h in concepts.half_open_files(board)
    ]
    out += [f"{side(h.color)} hole {name(h.square)}" for h in concepts.holes(board)]
    out += [
        f"{side(o.color)} outpost {name(o.square)}"
        + (f" with its {chess.piece_name(o.piece)}" if o.piece else "")
        for o in concepts.outposts(board)
    ]
    out += [f"{side(c)} bishop pair" for c in concepts.bishop_pair(board)]
    out += [
        f"{side(r.color)} rook on the seventh {name(r.square)}"
        for r in concepts.rooks_on_seventh(board)
    ]
    out += [
        f"{side(r.color)} rook on {'open' if r.open else 'half-open'} file {name(r.square)}"
        for r in concepts.rooks_on_open_files(board)
    ]
    out += [f"{side(s.color)} structure: {s.kind}" for s in structures(board)]
    return out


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


def _sheet_fens(month: str = SHEET_MONTH) -> list[str]:
    import duckdb

    source = (DATA_DIR / "dumps" / "positions-v2" / month / "*.parquet").as_posix()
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
    args = p.parse_args(argv)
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
