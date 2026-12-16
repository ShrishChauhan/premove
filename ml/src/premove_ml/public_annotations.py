"""Human main-reason labels from public Lichess study comments (plans/g6f-public-annotations.md).

Official API only, one request at a time, a full minute of rest after a 429. Comment text
belongs to its authors. Shrish accepted that risk on 2026-12-14 for labels only. The text is
tagged in memory and never written to the rows. A 25% hash pool keeps text for Claude's read of
100 rows, and `--score` deletes that pool. Everything stays in the gitignored `ml/data/`.
"""

import argparse
import hashlib
import io
import json
import random
import re
import time
import urllib.error
import urllib.request
from collections import Counter
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import IO, Any

import chess
import chess.pgn

from premove_chess import concepts
from premove_chess.coach_facts import saved
from premove_ml.dump_extract import phase_of

API = "https://lichess.org/api/study/by"
GAP_S = 1.0
RATE_LIMIT_S = 60.0
MAX_CHAPTERS = 400
"""Chapters read per account, so one account cannot fill the set."""
POOL_MOD = 4
"""One row in 4 keeps its text in the read pool. The first run used 20 and gave too few."""
TEXT_CAP = 500
_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"
)
_COMMAND = re.compile(r"\[%[^\]]*\]")
_STANDARD = ("Standard", "From Position")
_STUDY = re.compile(r"/study/([A-Za-z0-9]{8})")

_PHRASES = {
    "outpost": r"outposts?|strong squares?",
    "hole": r"holes?|weak squares?",
    "open_file": r"(?<!half-)(?<!half )(?<!semi-)(?<!semi )open(s|ed|ing)?( up)?( the)?( [a-h]-?)? ?files?",
    "half_open_file": r"(half|semi)[- ]?open",
    "isolated_pawn": r"isolated|isolani|iqp",
    "backward_pawn": r"backward",
    "doubled_pawn": r"doubled",
    "passed_pawn": r"passed pawns?|passers?",
    "lever": r"(pawn )?breaks?|levers?",
    "rook_on_seventh": r"(seventh|7th) rank",
    "threat_stopped": r"prevent(s|ed|ing)?|stop(s|ping)?|the threat|defends? against|parr(y|ies|ied)",
    "king_safety": r"attack(s|ing)? (on|against) the( enemy| black| white)? king|king ?side attack"
    r"|king attack|mating attack|king safety|exposed king",
}
TAGS = {k: re.compile(rf"\b(?:{v})\b", re.IGNORECASE) for k, v in _PHRASES.items()}
_PAWN_KINDS = {
    "isolated_pawn": concepts.isolated_pawns,
    "backward_pawn": concepts.backward_pawns,
    "doubled_pawn": concepts.doubled_pawns,
}


def clean(comment: str) -> str:
    """The comment without Lichess commands such as arrows, marks and clocks."""
    return " ".join(_COMMAND.sub(" ", comment).split())


def commented(game: chess.pgn.Game) -> Iterator[tuple[chess.Board, chess.Move, str]]:
    """Every commented move, variations too, with the board before it."""
    stack: list[chess.pgn.GameNode] = [game]
    while stack:
        node = stack.pop()
        for child in node.variations:
            text = clean(child.comment)
            if text and child.move:
                yield node.board(), child.move, text
        stack.extend(reversed(node.variations))


def tags(text: str) -> list[str]:
    """Tags whose phrase occurs in `text`, ordered by the first occurrence."""
    found = [(m.start(), tag) for tag, rx in TAGS.items() if (m := rx.search(text))]
    return [tag for _, tag in sorted(found)]


def _sets(
    board: chess.Board, after: chess.Board, fn: Callable[[chess.Board], list[Any]]
) -> tuple[set[Any], set[Any]]:
    return set(fn(board)), set(fn(after))


def confirms(board: chess.Board, move: chess.Move, tag: str) -> bool:
    """Our detector finds the concept and the move touches it (lands, uses the file, hits the pawn)."""
    me, to = board.turn, move.to_square
    piece = board.piece_type_at(move.from_square)
    after = board.copy(stack=False)
    after.push(move)
    if tag == "outpost":
        return any(o.square == to and o.color == me for o in concepts.outposts(after))
    if tag == "hole":
        old, new = _sets(board, after, concepts.holes)
        return any(h.square == to and h.color != me for h in new) or bool(new - old)
    if tag == "open_file":
        old, new = _sets(board, after, concepts.open_files)
        lands = piece in (chess.ROOK, chess.QUEEN) and chess.square_file(to) in new
        return lands or bool(new - old)
    if tag == "half_open_file":
        old, new = _sets(board, after, concepts.half_open_files)
        mine = {f.file for f in new if f.color == me}
        return (piece in (chess.ROOK, chess.QUEEN) and chess.square_file(to) in mine) or bool(
            new - old
        )
    if tag in _PAWN_KINDS:
        old, new = _sets(board, after, _PAWN_KINDS[tag])
        takes = any(p.square == to and p.color != me for p in old)
        hits = any(p.color != me and p.square in after.attacks(to) for p in new)
        return takes or hits or bool(new - old)
    if tag == "passed_pawn":
        old, new = _sets(board, after, concepts.passed_pawns)
        step = -8 if me == chess.WHITE else 8
        blocks = any(p.color != me and p.square + step == to for p in old)
        takes = any(p.square == to and p.color != me for p in old)
        return blocks or takes or bool(new - old)
    if tag == "lever":
        return any(lv.square == move.from_square and lv.to == to for lv in concepts.levers(board))
    if tag == "rook_on_seventh":
        return piece == chess.ROOK and any(r.square == to for r in concepts.rooks_on_seventh(after))
    if tag == "threat_stopped":
        return bool(saved(board, move))
    if tag == "king_safety":
        king = after.king(not me)
        near = chess.BB_KING_ATTACKS[king] if king is not None else 0
        return after.is_check() or bool(after.attacks_mask(to) & near)
    raise ValueError(tag)


def rows_for(game: chess.pgn.Game, study: str) -> Iterator[tuple[dict[str, Any], str]]:
    """Rows for each confirmed tag of each comment, with the comment for the read pool.

    `first` marks the confirmed tag whose phrase comes first in the comment.
    """
    for board, move, text in commented(game):
        hits = [t for t in tags(text) if confirms(board, move, t)]
        for i, tag in enumerate(hits):
            row = {
                "study": study,
                "fen": board.fen(),
                "move": move.uci(),
                "tag": tag,
                "first": i == 0,
                "phase": phase_of(board, board.ply() + 1),
            }
            yield row, text


type OpenUrl = Callable[[str], IO[bytes]]


def http_open(url: str) -> IO[bytes]:
    """One GET with a browser user agent. Lichess answers 404 to some default agents."""
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    response: IO[bytes] = urllib.request.urlopen(request, timeout=120)
    return response


def open_stream(url: str, open_url: OpenUrl, sleep: Callable[[float], None]) -> IO[bytes] | None:
    """Open `url`. After a 429, wait a full minute and retry, up to 3 times. None on 404."""
    for _ in range(4):
        try:
            return open_url(url)
        except urllib.error.HTTPError as err:
            if err.code == 404:
                return None
            if err.code != 429:
                raise
            sleep(RATE_LIMIT_S)
    raise RuntimeError(f"still rate limited: {url}")


def _pooled(row: dict[str, Any]) -> bool:
    key = f"{row['study']}|{row['fen']}|{row['move']}|{row['tag']}".encode()
    return int(hashlib.sha256(key).hexdigest(), 16) % POOL_MOD == 0


def collect(
    account: str, out: Path, seen: set[tuple[str, str, str]], open_url: OpenUrl
) -> dict[str, Any]:
    """Read one account's public studies. Appends rows and pool items. Returns the counts."""
    stats: dict[str, Any] = {
        "account": account,
        "studies": 0,
        "chapters": 0,
        "comments": 0,
        "tagged": 0,
        "rows": 0,
    }
    stream = open_stream(f"{API}/{account}/export.pgn?clocks=false", open_url, time.sleep)
    if stream is None:
        return stats
    studies: set[str] = set()
    with (
        stream,
        (out / "rows.jsonl").open("a") as rows,
        (out / "read-pool.jsonl").open("a") as pool,
    ):
        text_stream = io.TextIOWrapper(stream, encoding="utf-8")
        while stats["chapters"] < MAX_CHAPTERS and (game := chess.pgn.read_game(text_stream)):
            if game.errors or game.headers.get("Variant", "Standard") not in _STANDARD:
                continue
            m = _STUDY.search(game.headers.get("ChapterURL", game.headers.get("Site", "")))
            study = m.group(1) if m else account
            studies.add(study)
            stats["chapters"] += 1
            texts = [t for _, _, t in commented(game)]
            stats["comments"] += len(texts)
            stats["tagged"] += sum(1 for t in texts if tags(t))
            for row, text in rows_for(game, study):
                key = (" ".join(row["fen"].split()[:4]), row["move"], row["tag"])
                if key in seen:
                    continue
                seen.add(key)
                rows.write(json.dumps(row) + "\n")
                stats["rows"] += 1
                if _pooled(row):
                    pool.write(json.dumps({**row, "text": text[:TEXT_CAP]}) + "\n")
    stats["studies"] = len(studies)
    return stats


def _jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(x) for x in path.read_text().splitlines() if x] if path.exists() else []


def run(seeds: Path, out: Path) -> None:
    """Collect every seed account not in `done.jsonl`, one request at a time."""
    out.mkdir(parents=True, exist_ok=True)
    done = {d["account"] for d in _jsonl(out / "done.jsonl")}
    seen = {
        (" ".join(r["fen"].split()[:4]), r["move"], r["tag"]) for r in _jsonl(out / "rows.jsonl")
    }
    for account in [a.strip() for a in seeds.read_text().splitlines() if a.strip()]:
        if account in done:
            continue
        stats = collect(account, out, seen, http_open)
        with (out / "done.jsonl").open("a") as fh:
            fh.write(json.dumps(stats) + "\n")
        print(stats, flush=True)
        time.sleep(GAP_S)


def summary(out: Path) -> dict[str, Any]:
    """Counts per tag, the first-named tag per phase and the read result. No text."""
    rows, done = _jsonl(out / "rows.jsonl"), _jsonl(out / "done.jsonl")
    firsts: dict[str, Counter[str]] = {}
    for r in rows:
        if r["first"]:
            firsts.setdefault(r["phase"], Counter())[r["tag"]] += 1
    result = {
        **{k: sum(d[k] for d in done) for k in ("studies", "chapters", "comments", "tagged")},
        "accounts": sum(1 for d in done if d["chapters"]),
        "rows": len(rows),
        "comments_with_rows": len({(r["study"], r["fen"], r["move"]) for r in rows}),
        "per_tag": dict(Counter(r["tag"] for r in rows).most_common()),
        "first_per_phase": {p: dict(c.most_common()) for p, c in sorted(firsts.items())},
        "phase_mix": dict(Counter(r["phase"] for r in rows)),
    }
    read = out / "read.csv"
    if read.exists():
        marks = [line.split(",")[1] for line in read.read_text().splitlines()[1:] if line]
        result["read"] = {"main": marks.count("main"), "items": len(marks)}
    return result


def draw(out: Path, n: int = 100, seed: int = 7) -> None:
    """Draw the read items from the pool into `read-items.jsonl`."""
    pool = _jsonl(out / "read-pool.jsonl")
    items = random.Random(seed).sample(pool, min(n, len(pool)))
    with (out / "read-items.jsonl").open("w") as fh:
        for i, item in enumerate(items):
            board = chess.Board(item["fen"])
            san = board.san(chess.Move.from_uci(item["move"]))
            fh.write(json.dumps({"id": i, "tag": item["tag"], "san": san, **item}) + "\n")


def main() -> None:
    """Run the collection, draw the read items or score, as the flags say."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--seeds", type=Path)
    ap.add_argument("--draw", action="store_true", help="draw the 100 read items")
    ap.add_argument("--score", action="store_true", help="write summary.json, delete the text")
    args = ap.parse_args()
    if args.seeds:
        run(args.seeds, args.out)
    if args.draw:
        draw(args.out)
    if args.score:
        (args.out / "summary.json").write_text(json.dumps(summary(args.out), indent=1))
        for name in ("read-pool.jsonl", "read-items.jsonl"):
            (args.out / name).unlink(missing_ok=True)


if __name__ == "__main__":
    main()
