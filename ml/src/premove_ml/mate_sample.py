"""MATE strategy reader for the G6a quality sample (plans/g6a-mate-quality.md).

Streams the strategy zip without extracting it, counts phrasings, draws a fixed
random sample and adds board facts for Claude's reading. Offline research only:
the data's licence is unconfirmed, so nothing here feeds the product.
"""

import argparse
import json
import random
import re
import zipfile
from collections import Counter
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import chess

_INPUT = re.compile(
    r'"(?P<fen>[^"]+)".*?MoveA:(?P<a>\w+) (?P<ta>.*?) MoveB:(?P<b>\w+) (?P<tb>.*)$', re.DOTALL
)


def _files(z: zipfile.ZipFile) -> list[str]:
    names = [n for n in z.namelist() if n.startswith("strategy/") and n.endswith(".jsonl")]
    return sorted(names)


def _lines(z: zipfile.ZipFile, name: str) -> Iterator[bytes]:
    with z.open(name) as fh:
        for line in fh:
            if line.strip():
                yield line


def parse_item(rec: dict[str, Any]) -> dict[str, Any]:
    """FEN, the two candidate moves with their text, and the move MATE marks better."""
    m = _INPUT.search(rec["input"])
    if m is None:
        raise ValueError("unknown MATE input format")
    moves = [[m["a"], m["ta"].strip()], [m["b"], m["tb"].strip()]]
    better = str(rec["output"]).split(":", 1)[-1].strip()
    return {"fen": m["fen"], "moves": moves, "better": better}


def draw(path: Path, n: int, seed: int) -> tuple[list[dict[str, Any]], int, dict[str, int]]:
    """Pass 1 counts lines and phrasings. Pass 2 keeps n seeded global line numbers."""
    phrasings: Counter[str] = Counter()
    counts: dict[str, int] = {}
    with zipfile.ZipFile(path) as z:
        for name in _files(z):
            k = 0
            for line in _lines(z, name):
                item = parse_item(json.loads(line))
                phrasings.update(text for _, text in item["moves"])
                k += 1
            counts[name] = k
        total = sum(counts.values())
        picks = sorted(random.Random(seed).sample(range(total), n))
        sample: list[dict[str, Any]] = []
        offset = 0
        for name in _files(z):
            wanted = {p - offset for p in picks if offset <= p < offset + counts[name]}
            if wanted:
                for i, line in enumerate(_lines(z, name)):
                    if i in wanted:
                        item = parse_item(json.loads(line))
                        sample.append({"file": name, "line": i, **item})
            offset += counts[name]
    return sample, total, dict(phrasings)


def facts(fen: str, uci: str) -> dict[str, Any]:
    """Board facts that let a reader check a strategy claim for one move."""
    board = chess.Board(fen)
    move = chess.Move.from_uci(uci)
    if move not in board.legal_moves:
        return {"legal": False}
    piece = board.piece_at(move.from_square)
    assert piece is not None
    captured = board.piece_at(move.to_square)
    before = len(board.attacks(move.from_square))
    capture = board.is_capture(move)
    board.push(move)
    rank = chess.square_rank(move.to_square) + 1
    return {
        "legal": True,
        "piece": piece.symbol().upper(),
        "capture": capture,
        "captured": captured.symbol().upper() if captured else None,
        "check": board.is_check(),
        "mobility_before": before,
        "mobility_after": len(board.attacks(move.to_square)),
        "pawn_rank": rank if piece.color == chess.WHITE else 9 - rank,
        "recapture_on_to": board.is_attacked_by(board.turn, move.to_square),
    }


_VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 0,
}


def text_group(text: str) -> str:
    """MATE's strategy group for one explanation, read from its words."""
    t = text.lower()
    if re.search(r"\bking\b", t):
        return "king_safety"
    if "pawn" in t:
        return "space" if re.search(r"kingside|queenside|center", t) else "structure"
    if re.search(r"valu|minor|lesser|smaller", t):
        return "material"
    return "activity"


def rule_group(fen: str, uci: str) -> str:
    """The group a five-branch move-type rule gives. G6a found MATE matches it on every item."""
    board = chess.Board(fen)
    move = chess.Move.from_uci(uci)
    piece, target = board.piece_at(move.from_square), board.piece_at(move.to_square)
    assert piece is not None
    king = board.king(not board.turn)
    assert king is not None
    if piece.piece_type == chess.PAWN:
        if target is not None and target.piece_type == chess.PAWN:
            return "structure"
        if not board.is_capture(move):
            return "space"
    if target is not None and _VALUES[target.piece_type] > _VALUES[piece.piece_type]:
        return "material"
    board.push(move)
    defended = board.is_attacked_by(board.turn, move.to_square)
    if target is not None and defended and chess.square_distance(move.to_square, king) <= 2:
        return "king_safety"
    return "activity"


def main(argv: Sequence[str] | None = None) -> int:
    """Write sample.jsonl and phrasings.json for the G6a reading."""
    p = argparse.ArgumentParser(description="Draw the G6a MATE strategy sample.")
    p.add_argument("--zip", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--n", type=int, default=100)
    p.add_argument("--seed", type=int, default=6)
    args = p.parse_args(argv)
    sample, total, phrasings = draw(args.zip, args.n, args.seed)
    args.out.mkdir(parents=True, exist_ok=True)
    agree = 0
    with (args.out / "sample.jsonl").open("w", encoding="utf-8", newline="\n") as fh:
        for s in sample:
            s["facts"] = {uci: facts(s["fen"], uci) for uci, _ in s["moves"]}
            s["groups"] = {uci: [text_group(t), rule_group(s["fen"], uci)] for uci, t in s["moves"]}
            agree += sum(a == b for a, b in s["groups"].values())
            fh.write(json.dumps(s) + "\n")
    ranked = dict(sorted(phrasings.items(), key=lambda kv: -kv[1]))
    groups: Counter[str] = Counter()
    for text, k in ranked.items():
        groups[text_group(text)] += k
    summary = {
        "items": total,
        "explanations": 2 * total,
        "distinct": len(ranked),
        "groups": dict(groups),
        "rule_agreement": [agree, 2 * len(sample)],
        "phrasings": ranked,
    }
    print(f"rule agreement {agree} of {2 * len(sample)}, groups {dict(groups)}")
    (args.out / "phrasings.json").write_text(
        json.dumps(summary, indent=1), encoding="utf-8", newline="\n"
    )
    print(
        f"items {total}, explanations {2 * total}, distinct phrasings {len(ranked)}, sample {len(sample)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
