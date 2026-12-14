"""Check our relation facts against Lichess puzzle themes (G6b).

Run from the repo root:

    uv run --package premove-ml python -I -m premove_ml.puzzle_theme_check --puzzles <parquet>

A puzzle FEN is the position before the opponent's last move, `Moves[0]`. The solver plays
`Moves[1]`, `Moves[3]` and so on. Each solver move gets the fact graph's reasons, with no
engine. The script draws a stratified sample, counts agreement per fact kind, and writes a
read sheet of disagreements. Claude reads the sheet and writes the verdicts by hand.
"""

import argparse
import csv
import json
import random
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import chess
import duckdb

from premove_chess.coach_facts import _reasons
from premove_chess.relations import hanging, pins
from premove_chess.themes import puzzle_start

STRATA: dict[str, tuple[str, ...]] = {
    "fork": ("fork",),
    "pin": ("pin",),
    "skewer": ("skewer",),
    "discovered": ("discoveredAttack",),
    "overloaded": ("deflection", "capturingDefender"),
    "hanging": ("hangingPiece",),
}
"""The G6b sample strata. They stay fixed, so a rerun draws the same puzzles."""

KINDS: dict[str, tuple[str, ...]] = {
    "fork": ("fork",),
    "pin": ("pin",),
    "skewer": ("skewer",),
    "discovered": ("discoveredAttack", "discoveredCheck"),
    "hanging": ("hangingPiece",),
}
"""Our fact kind and the puzzle themes that name it (G6c map).

No theme names overloaded. Deflection and capturing the defender remove a defender with one duty.
"""

BANDS = ("<1200", "1200-1599", "1600-1999", "2000+")
_BAND_SQL = (
    "case when Rating < 1200 then '<1200' when Rating < 1600 then '1200-1599' "
    "when Rating < 2000 then '1600-1999' else '2000+' end"
)

_TAGS: dict[str, str] = {
    "fork": "fork",
    "pin": "pin",
    "skewer": "skewer",
    "discoveredAttack": "discovered",
    "hangingPiece": "hanging",
    "attraction": "overloaded",
    "kingsideAttack": "king_safety",
    "queensideAttack": "king_safety",
    "exposedKing": "king_safety",
    "advancedPawn": "passed_pawn",
    "promotion": "passed_pawn",
    "underPromotion": "passed_pawn",
    "defensiveMove": "threat_stopped",
    "quietMove": "quiet",
    "trappedPiece": "gap",
    "zugzwang": "gap",
}
"""The research plan's map from puzzle theme to our tag. Mates are matched by name."""


def tags(themes: Sequence[str]) -> list[str]:
    """Our tags for a puzzle's themes, sorted and unique."""
    out = {_TAGS[t] for t in themes if t in _TAGS}
    out |= {"mate" for t in themes if t == "mate" or t.endswith("Mate") or t.startswith("mateIn")}
    return sorted(out)


def solver_moves(fen: str, moves: str) -> list[tuple[chess.Board, chess.Move]]:
    """Each solver move with the position before it. Opponent replies are played, not kept."""
    board, line = puzzle_start(fen, moves)
    out = []
    for i, uci in enumerate(line):
        move = chess.Move.from_uci(uci)
        if i % 2 == 0:
            out.append((board.copy(stack=False), move))
        board.push(move)
    return out


def _used_pins(board: chess.Board, move: chess.Move) -> list[str]:
    """Texts for enemy pins that exist before the move and that the move uses.

    The move uses a pin when it takes the pinned piece or attacks it. It also uses one when it
    lands on a square the pinned piece guards off its pin line, so the piece cannot take back.
    """
    after = board.copy(stack=False)
    after.push(move)
    to, out = move.to_square, []
    for p in pins(board):
        if p.color == board.turn:
            continue
        line = chess.SquareSet(chess.between(p.pinner, p.behind)) | {p.pinner}
        guards = to in board.attacks(p.pinned) and to not in line
        if to == p.pinned or p.pinned in after.attacks(to) or guards:
            name = chess.piece_name(board.piece_type_at(p.pinned) or chess.PAWN)
            out.append(
                f"{board.san(move)} uses the pin of the {name} on {chess.square_name(p.pinned)}."
            )
    return out


def move_facts(board: chess.Board, move: chess.Move) -> dict[str, list[str]]:
    """Our fact kinds that fire for one move, each with its fact texts.

    Pin also fires when the move uses a pin that exists before it (G6c map). The fact graph
    states only pins the move creates.
    """
    out: dict[str, list[str]] = {}
    for item in _reasons(board, move, board.san(move)):
        if item[0] in KINDS:
            out.setdefault(item[0], []).append(item[1])
    if used := _used_pins(board, move):
        out.setdefault("pin", []).extend(used)
    taken = board.piece_type_at(move.to_square)
    if taken and move.to_square in {h.square for h in hanging(board)}:
        name = f"{chess.piece_name(taken)} on {chess.square_name(move.to_square)}"
        out["hanging"] = [f"{board.san(move)} takes the hanging {name}."]
    return out


def puzzle_facts(fen: str, moves: str) -> list[dict[str, list[str]]]:
    """Our facts per solver move of one puzzle."""
    return [move_facts(b, m) for b, m in solver_moves(fen, moves)]


def _fires(row: Mapping[str, Any], kind: str, first: bool) -> bool:
    facts = row["facts"][:1] if first else row["facts"]
    return any(kind in f for f in facts)


def _tagged(row: Mapping[str, Any], kind: str) -> bool:
    return any(t in row["themes"] for t in KINDS[kind])


def agreement(rows: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, int]]:
    """Per kind: tagged and untagged counts, and where the fact fires, first or any move."""
    out = {}
    for kind in KINDS:
        c = dict.fromkeys(
            ("tagged", "tagged_first", "tagged_any", "untagged", "untagged_first", "untagged_any"),
            0,
        )
        for row in rows:
            side = "tagged" if _tagged(row, kind) else "untagged"
            c[side] += 1
            c[f"{side}_first"] += _fires(row, kind, True)
            c[f"{side}_any"] += _fires(row, kind, False)
        out[kind] = c
    return out


def pick_reads(
    rows: Sequence[Mapping[str, Any]], kind: str, per_side: int, first: bool = False
) -> list[tuple[str, Mapping[str, Any]]]:
    """Up to 2 x `per_side` disagreements: misses first, extras next. A short side is refilled.

    `first` judges the first solver move only. Hanging needs it: later captures in a won line
    take loose pieces in most puzzles.
    """
    misses = [("miss", r) for r in rows if _tagged(r, kind) and not _fires(r, kind, first)]
    extras = [("extra", r) for r in rows if not _tagged(r, kind) and _fires(r, kind, first)]
    total = 2 * per_side
    n_extra = min(len(extras), max(per_side, total - len(misses)))
    n_miss = min(len(misses), total - n_extra)
    return misses[:n_miss] + extras[:n_extra]


def draw(
    path: Path,
    seed: int,
    per: int,
    rest: int,
    kinds: Mapping[str, tuple[str, ...]] = STRATA,
) -> list[dict[str, Any]]:
    """Stratified train-split sample: `per` per kind and band, then `rest` per band.

    Strata fill in order. A puzzle already drawn is skipped. The order inside a stratum is
    the hash of the id and the seed, so a seed always gives the same sample.
    """
    con = duckdb.connect()
    con.sql("set memory_limit='1GB'; set threads=2")
    src = f"read_parquet('{path.as_posix()}')"
    taken: dict[str, dict[str, Any]] = {}
    strata: list[tuple[str, int]] = [
        (" or ".join(f"list_contains(string_split(Themes, ' '), '{t}')" for t in themes), per)
        for themes in kinds.values()
    ]
    strata.append(("true", rest))
    for where, n in strata:
        for band in BANDS:
            q = (
                f"select PuzzleId, FEN, Moves, Rating, NbPlays, Popularity, Themes, split "
                f"from {src} where split = 'train' and ({where}) and {_BAND_SQL} = ? "
                f"order by hash(PuzzleId || ?) limit ?"
            )
            got = 0
            for r in con.execute(q, [band, str(seed), n + len(taken)]).fetchall():
                if got == n:
                    break
                if r[0] in taken:
                    continue
                got += 1
                taken[r[0]] = {
                    "id": r[0],
                    "fen": r[1],
                    "moves": r[2],
                    "rating": r[3],
                    "band": band,
                    "plays": r[4],
                    "popularity": r[5],
                    "themes": r[6].split(),
                    "split": r[7],
                }
    return list(taken.values())


def _sheet_item(key: str, side: str, row: Mapping[str, Any]) -> str:
    board, line = puzzle_start(row["fen"], row["moves"])
    sans, b = [], board.copy(stack=False)
    for uci in line:
        move = chess.Move.from_uci(uci)
        sans.append(b.san(move))
        b.push(move)
    turn = "White" if board.turn == chess.WHITE else "Black"
    facts = [
        f"  move {i + 1}: " + " ".join(t for v in f.values() for t in v)
        for i, f in enumerate(row["facts"])
        if f
    ]
    return "\n".join(
        [
            f"### {key} {side} {row['id']} ({row['rating']})",
            f"{turn} to move. Line: {' '.join(sans)}",
            f"Themes: {' '.join(row['themes'])}",
            "Facts:",
            *(facts or ["  none"]),
            "```",
            str(board),
            "```",
            "",
        ]
    )


def main(argv: Sequence[str] | None = None) -> None:
    """Draw, run the facts, write labels, agreement, read sheet and a blank verdict file."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--puzzles", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("ml/data/puzzle-themes-v1"))
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args(argv)
    rows = draw(args.puzzles, args.seed, per=75, rest=50)
    for row in rows:
        row["facts"] = puzzle_facts(row["fen"], row["moves"])
        row["tags"] = tags(row["themes"])
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / "labels.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        f.writelines(json.dumps(r) + "\n" for r in rows)
    played = [r for r in rows if r["plays"] >= 1000]
    report = {"n": len(rows), "n_plays_1000": len(played), "all": agreement(rows)}
    report["plays_1000"] = agreement(played)
    (args.out / "agreement.json").write_text(json.dumps(report, indent=1), newline="\n")
    sheet, verdicts = ["# Read sheet (G6b, G6c map)", ""], []
    mixed = random.Random(args.seed).sample(rows, len(rows))
    for kind in KINDS:
        sheet.append(f"## {kind}\n")
        for i, (side, item) in enumerate(pick_reads(mixed, kind, 25, first=kind == "hanging"), 1):
            sheet.append(_sheet_item(f"{kind}-{i}", side, item))
            verdicts.append([kind, i, item["id"], side, "", ""])
    (args.out / "readsheet.md").write_text("\n".join(sheet), encoding="utf-8", newline="\n")
    # Claude fills the verdicts by hand. A rerun keeps them.
    if not (args.out / "verdicts.csv").exists():
        with (args.out / "verdicts.csv").open("w", encoding="utf-8", newline="") as f:
            csv.writer(f, lineterminator="\n").writerows(
                [["kind", "n", "id", "side", "verdict", "note"], *verdicts]
            )
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
