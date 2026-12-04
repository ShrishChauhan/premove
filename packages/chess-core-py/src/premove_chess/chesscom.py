"""Chess.com archive game parser. A port of `packages/chess-core/src/chesscom.ts`.

It returns the same `Game` as the Lichess parser. Chess.com `daily` becomes the `correspondence`
speed, with no clock. Chess.com sends no opening or division. `accuracies` is never read.
"""

import io
import re
from typing import Any

import chess
import chess.pgn

from premove_chess.types import (
    Color,
    Division,
    Game,
    GameClock,
    Move,
    Player,
    Players,
    SkippedGame,
)

_START_POSITION = chess.STARTING_FEN.split()[:4]
_TIME_CONTROL = re.compile(r"^(\d+)(?:\+(\d+))?$")


def parse_chesscom_game(raw: Any) -> Game | SkippedGame:
    """Parses one game of a Chess.com monthly archive.

    Args:
        raw: One entry of the archive's `games` list, already parsed from JSON.

    Returns:
        The game, or a skip with its reason.
    """
    if not isinstance(raw, dict) or not isinstance(raw.get("uuid"), str):
        return SkippedGame(reason="missing-fields")
    game_id: str = raw["uuid"]
    pgn = raw.get("pgn")
    if not isinstance(pgn, str):
        return SkippedGame(id=game_id, reason="missing-fields")
    if raw.get("rules") != "chess":
        return SkippedGame(id=game_id, reason="variant")
    # Only the headers here. The moves are read after the setup checks.
    headers = chess.pgn.read_headers(io.StringIO(pgn))
    fen_header = headers.get("FEN") if headers else None
    if not _is_start(raw.get("initial_setup")) or not _is_start(fen_header):
        return SkippedGame(id=game_id, reason="from-position")

    clock = _read_time_control(raw.get("time_control"))
    moves = _read_moves(pgn, with_clocks=clock is not None)
    if moves is None:
        return SkippedGame(id=game_id, reason="illegal-move")
    if not moves:
        return SkippedGame(id=game_id, reason="no-moves")

    white: dict[str, Any] = raw.get("white") or {}
    black: dict[str, Any] = raw.get("black") or {}
    winner: Color | None = (
        "white"
        if white.get("result") == "win"
        else "black"
        if black.get("result") == "win"
        else None
    )
    # The loser's result code, like `checkmated` or `timeout`. A draw has one code on both sides.
    loser = black if winner == "white" else white
    time_class: str = raw.get("time_class", "")
    return Game(
        id=game_id,
        rated=raw.get("rated", False),
        speed="correspondence" if time_class == "daily" else time_class,
        perf=time_class,
        created_at=raw.get("end_time", 0) * 1000,
        status=loser.get("result", ""),
        winner=winner,
        players=Players(white=_player(white), black=_player(black)),
        division=Division(),
        clock=clock,
        moves=moves,
        provider="chesscom",
    )


def _is_start(fen: str | None) -> bool:
    """A missing setup means the start position. Only the first four FEN fields set it."""
    return fen is None or fen.split()[:4] == _START_POSITION


def _read_time_control(text: str | None) -> GameClock | None:
    """`180+2` gives 18000 and 200 cs. Daily games send `1/86400`, which has no clock."""
    match = _TIME_CONTROL.match(text or "")
    if match is None:
        return None
    return GameClock(int(match[1]) * 100, int(match[2] or 0) * 100)


# Returns None when a SAN is illegal or the movetext holds a variation, like the TS port.
def _read_moves(pgn: str, *, with_clocks: bool) -> list[Move] | None:
    game = chess.pgn.read_game(io.StringIO(pgn))
    if game is None or game.errors:
        return None
    if any(len(node.variations) > 1 for node in game.mainline()) or len(game.variations) > 1:
        return None
    moves: list[Move] = []
    # python-chess keeps each comment on its own node, so a repeated position keeps its clock.
    for ply, node in enumerate(game.mainline()):
        board = node.parent.board() if node.parent else chess.Board()
        clock = node.clock() if with_clocks else None
        color: Color = "white" if ply % 2 == 0 else "black"
        moves.append(
            Move(
                ply=ply,
                color=color,
                san=node.san(),
                uci=node.move.uci(),
                fen_before=board.fen(),
                # `%clk` is the mover's clock after the move, the same as Lichess `clocks[ply]`.
                # Rounding turns float seconds like 179.9 into exact centiseconds.
                clock_after_cs=None if clock is None else round(clock * 100),
            )
        )
    return moves


def _player(raw: dict[str, Any]) -> Player:
    username = raw.get("username")
    return Player(
        user_id=username.lower() if username else None,
        name=username or None,
        rating=raw.get("rating"),
    )
