"""Chess.com import: one monthly-archive game becomes a `games` row and a stored line.

The browser fetches the archives and uploads each game as one JSON line. The server keeps
only `STORED_KEYS` and re-serializes them, so Chess.com `accuracies` is never stored.
The stored line stays Chess.com-shaped. `premove_chess.parse_chesscom_game` reads it.
"""

import json
import re
from datetime import UTC, datetime
from typing import Any

import chess

from premove.importer.sync import RATING_MAX, RATING_MIN, GameRow

STORED_KEYS = frozenset(
    {
        "uuid",
        "url",
        "pgn",
        "time_control",
        "time_class",
        "rated",
        "rules",
        "initial_setup",
        "end_time",
        "white",
        "black",
    }
)
"""The top-level keys a stored line keeps. Everything else is dropped."""

PLAYER_KEYS = ("username", "rating", "result")
"""The keys each side keeps."""

# Chess.com `daily` is stored as `correspondence`, the Lichess speed name.
SPEEDS = {"bullet": "bullet", "blitz": "blitz", "rapid": "rapid", "daily": "correspondence"}
# Result codes that end a game in a draw. Both sides carry the same code.
DRAW_CODES = frozenset(
    {"agreed", "repetition", "stalemate", "insufficient", "50move", "timevsinsufficient"}
)

_START = chess.STARTING_FEN.split()[:4]
_FEN_HEADER = re.compile(r'^\[FEN "([^"]*)"\]', re.MULTILINE)
_HEADER_LINE = re.compile(r"^\[.*\]\s*$", re.MULTILINE)
_COMMENT = re.compile(r"\{[^}]*\}")
# Move numbers, results and NAGs. Anything else in the movetext is a move.
_NOT_A_MOVE = re.compile(r"^(\d+\.+|1-0|0-1|1/2-1/2|\*|\$\d+)$")


def chesscom_row(line: str, username_lower: str) -> GameRow | None:
    """Read one uploaded archive game into a `games` row from the owner's view.

    The skip rules match `premove_chess.parse_chesscom_game`, without replaying moves.

    Args:
        line: One archive game as JSON.
        username_lower: The owner's Chess.com username, lowercased.

    Returns:
        The row with the whitelisted line, or None for bad JSON, missing fields, a variant,
        a non-standard start, no moves, an unknown time class, or a game the owner did not play.
    """
    try:
        raw = json.loads(line)
    except json.JSONDecodeError:
        return None
    if not isinstance(raw, dict):
        return None
    game_id = raw.get("uuid")
    pgn = raw.get("pgn")
    end_time = raw.get("end_time")
    time_class = raw.get("time_class")
    speed = SPEEDS.get(time_class) if isinstance(time_class, str) else None
    if not isinstance(game_id, str) or not isinstance(pgn, str):
        return None
    if isinstance(end_time, bool) or not isinstance(end_time, int) or speed is None:
        return None
    if raw.get("rules") != "chess" or not _starts_normally(raw.get("initial_setup"), pgn):
        return None
    if not _has_moves(pgn):
        return None
    color = _owner_color(raw, username_lower)
    if color is None:
        return None
    owner: dict[str, Any] = raw[color]
    code = owner.get("result")
    result = "win" if code == "win" else "draw" if code in DRAW_CODES else "loss"
    return GameRow(
        provider_game_id=game_id,
        played_at=datetime.fromtimestamp(end_time, tz=UTC),
        speed=speed,
        color=color,
        result=result,
        rating=_rating(owner.get("rating")),
        line=json.dumps(_whitelist(raw), separators=(",", ":")),
    )


def _starts_normally(initial_setup: Any, pgn: str) -> bool:
    """A missing setup means the start position. Only the first four FEN fields set it."""
    header = _FEN_HEADER.search(pgn)
    for fen in (initial_setup, header[1] if header else None):
        if fen is not None and (not isinstance(fen, str) or fen.split()[:4] != _START):
            return False
    return True


def _has_moves(pgn: str) -> bool:
    movetext = _COMMENT.sub(" ", _HEADER_LINE.sub("", pgn))
    return any(not _NOT_A_MOVE.match(token) for token in movetext.split())


def _owner_color(raw: dict[str, Any], username_lower: str) -> str | None:
    for color in ("white", "black"):
        side = raw.get(color)
        name = side.get("username") if isinstance(side, dict) else None
        if isinstance(name, str) and name.lower() == username_lower:
            return color
    return None


def _rating(rating: Any) -> int | None:
    """The rating, or None when missing, not an integer or out of range."""
    if isinstance(rating, bool) or not isinstance(rating, int):
        return None
    return rating if RATING_MIN <= rating <= RATING_MAX else None


def _whitelist(raw: dict[str, Any]) -> dict[str, Any]:
    kept = {key: value for key, value in raw.items() if key in STORED_KEYS}
    for color in ("white", "black"):
        side = raw.get(color)
        if isinstance(side, dict):
            kept[color] = {key: side[key] for key in PLAYER_KEYS if key in side}
    return kept
