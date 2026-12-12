"""Deep evals from the Lichess cloud eval DB, with the engine as the fallback (G1b).

The Lichess eval DB holds deep Stockfish evals of positions people analysed on the site. Its
data is CC0. `/api/cloud-eval` answers 404 when it has no eval for a position. The oracle then
asks the fallback engine. Lichess asks for one request at a time and a full minute of rest
after a 429.

Evals are from White's view, as the coach facts expect. Answers are cached by EPD (the FEN
without move counters), the key of the eval DB, so a rerun makes no request.
"""

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

import chess

from premove_chess import Cp, Eval, Mate
from premove_chess.coach_facts import Analysis, Oracle

URL = "https://lichess.org/api/cloud-eval"
MIN_DEPTH = 20
"""Shallower cloud evals are not deeper than the fallback search, so they are skipped."""
GAP_S = 1.0
"""Seconds between live requests."""
RATE_LIMIT_S = 60.0
_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"
)

type Fetch = Callable[[str], tuple[int, dict[str, Any] | None]]


def http_fetch(fen: str) -> tuple[int, dict[str, Any] | None]:
    """One GET to the cloud eval API. Returns the status and the JSON body when it is 200."""
    query = urllib.parse.urlencode({"fen": fen, "multiPv": 1})
    request = urllib.request.Request(f"{URL}?{query}", headers={"User-Agent": _USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as err:
        return err.code, None


def epd(fen: str) -> str:
    """The FEN without the move counters."""
    return " ".join(fen.split()[:4])


def ply_bucket(fen: str) -> str:
    """The game ply of a FEN in buckets of 20: 0-19, 20-39, 40-59 or 60+."""
    ply = chess.Board(fen).ply()
    low = min(ply // 20, 3) * 20
    return "60+" if low == 60 else f"{low}-{low + 19}"


def _read(fen: str, body: dict[str, Any]) -> Analysis | None:
    """The eval and the legal prefix of the PV.

    Castling written as king takes rook becomes the standard king move.
    """
    pvs = body.get("pvs") or []
    if body.get("depth", 0) < MIN_DEPTH or not pvs:
        return None
    pv = pvs[0]
    value: Eval = Mate(int(pv["mate"])) if "mate" in pv else Cp(int(pv["cp"]))
    board, moves = chess.Board(fen), []
    for uci in str(pv.get("moves", "")).split():
        try:
            move = board.parse_uci(uci)
        except ValueError:
            break
        moves.append(move.uci())
        board.push(move)
    return value, moves


class CloudEvalOracle:
    """Answers from the cloud eval DB when it is deep enough, else from the fallback."""

    def __init__(
        self,
        fallback: Oracle,
        cache_path: Path,
        fetch: Fetch = http_fetch,
        wait: Callable[[float], None] = time.sleep,
    ) -> None:
        """Load the cache. A missing file starts an empty one."""
        self.fallback, self.cache_path, self.fetch, self.wait = fallback, cache_path, fetch, wait
        self.cache: dict[str, Any] = (
            json.loads(cache_path.read_text("utf-8")) if cache_path.exists() else {}
        )
        self.seen: dict[str, tuple[str, bool]] = {}

    def _lookup(self, fen: str) -> Analysis | None:
        key = epd(fen)
        if key not in self.cache:
            try:
                status, body = self.fetch(fen)
            except OSError:
                # A dropped connection or a bad certificate: the engine answers, nothing cached.
                return None
            self.wait(GAP_S)
            if status == 429:
                self.wait(RATE_LIMIT_S)
                status, body = self.fetch(fen)
            if status == 429:
                return None
            found = _read(fen, body) if status == 200 and body else None
            self.cache[key] = None if found is None else [_dump(found[0]), found[1]]
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            self.cache_path.write_text(json.dumps(self.cache), "utf-8", newline="\n")
        row = self.cache[key]
        return None if row is None else (_load(row[0]), list(row[1]))

    def analyse(self, fen: str) -> Analysis:
        """The cloud eval, or the fallback's answer."""
        found = self._lookup(fen)
        self.seen.setdefault(epd(fen), (ply_bucket(fen), found is not None))
        return found if found is not None else self.fallback.analyse(fen)

    def analyse_without(self, fen: str, uci: str) -> Analysis:
        """The forbid probe (G2e2). The cloud has none, so the fallback engine searches it.

        Raises:
            KeyError: The fallback cannot forbid a move.
        """
        forbid = getattr(self.fallback, "analyse_without", None)
        if forbid is None:
            raise KeyError(fen)
        result: Analysis = forbid(fen, uci)
        return result

    def hit_rates(self) -> dict[str, dict[str, int]]:
        """Positions asked and cloud hits, per ply bucket, sorted by bucket."""
        out: dict[str, dict[str, int]] = {}
        for bucket, hit in self.seen.values():
            row = out.setdefault(bucket, {"positions": 0, "hits": 0})
            row["positions"] += 1
            row["hits"] += hit
        return dict(sorted(out.items(), key=lambda kv: int(kv[0].split("-")[0].rstrip("+"))))


def _dump(value: Eval) -> dict[str, int]:
    return {"mate": value.mate} if isinstance(value, Mate) else {"cp": value.cp}


def _load(row: dict[str, int]) -> Eval:
    return Mate(row["mate"]) if "mate" in row else Cp(row["cp"])
