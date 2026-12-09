"""Exact endgame outcomes from the Lichess tablebase API (G2b).

`tablebase.lichess.org/standard` answers every position with 7 pieces or fewer. The category
already applies the 50-move rule from the FEN's halfmove clock, so answers are cached by the
FEN without the fullmove number. One request at a time, a full minute of rest after a 429.
The `.ovh` host fails TLS on some networks that re-sign it, so the client uses `.org`.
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

from premove_chess.tablebase import Outcome, in_range, outcome

URL = "https://tablebase.lichess.org/standard"
GAP_S = 1.0
"""Seconds between live requests."""
RATE_LIMIT_S = 60.0
_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"
)

type Fetch = Callable[[str], tuple[int, dict[str, Any] | None]]


def http_fetch(fen: str) -> tuple[int, dict[str, Any] | None]:
    """One GET to the tablebase API. Returns the status and the JSON body when it is 200."""
    query = urllib.parse.urlencode({"fen": fen})
    request = urllib.request.Request(f"{URL}?{query}", headers={"User-Agent": _USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as err:
        return err.code, None


def key(fen: str) -> str:
    """The FEN without the fullmove number. The halfmove clock can change the outcome."""
    return " ".join(fen.split()[:5])


class LichessTablebase:
    """A `Tablebase` that asks the Lichess API and caches every answer in a JSON file."""

    def __init__(
        self,
        cache_path: Path,
        fetch: Fetch = http_fetch,
        wait: Callable[[float], None] = time.sleep,
    ) -> None:
        """Load the cache. A missing file starts an empty one."""
        self.cache_path, self.fetch, self.wait = cache_path, fetch, wait
        self.cache: dict[str, Outcome | None] = (
            json.loads(cache_path.read_text("utf-8")) if cache_path.exists() else {}
        )
        self.asked = 0
        """Positions in range this run, cached or not."""

    def probe(self, fen: str) -> Outcome | None:
        """The outcome for the side to move, or None out of range or on a failed request."""
        if not in_range(chess.Board(fen)):
            return None
        self.asked += 1
        k = key(fen)
        if k not in self.cache:
            status, body = self.fetch(fen)
            self.wait(GAP_S)
            if status == 429:
                self.wait(RATE_LIMIT_S)
                status, body = self.fetch(fen)
            if status != 200 or body is None:
                return None
            self.cache[k] = outcome(str(body.get("category", "")))
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            self.cache_path.write_text(json.dumps(self.cache), "utf-8", newline="\n")
        return self.cache[k]
