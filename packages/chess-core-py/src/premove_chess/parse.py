"""Lichess games export parser. A port of `packages/chess-core/src/parse.ts`."""

import json
from typing import Any

import chess

from premove_chess.types import (
    Color,
    Cp,
    Division,
    Eval,
    Game,
    GameClock,
    Mate,
    Move,
    Opening,
    ParseResult,
    Player,
    Players,
    SkippedGame,
)


def parse_games(ndjson: str) -> ParseResult:
    """Parses a Lichess games export in ndjson format.

    Args:
        ndjson: The response body: one JSON game per line.

    Returns:
        The games that parsed, and the lines that did not, with a reason.
    """
    result = ParseResult()
    for line in ndjson.split("\n"):
        if line.strip() == "":
            continue
        try:
            raw = json.loads(line)
        except json.JSONDecodeError:
            result.skipped.append(SkippedGame(reason="not-json"))
            continue
        parsed = parse_game(raw)
        if isinstance(parsed, Game):
            result.games.append(parsed)
        else:
            result.skipped.append(parsed)
    return result


def parse_game(raw: Any) -> Game | SkippedGame:
    """Parses one game of the Lichess export.

    Args:
        raw: One export line, already parsed from JSON.

    Returns:
        The game, or a skip with its reason.
    """
    if not isinstance(raw, dict) or not isinstance(raw.get("id"), str):
        return SkippedGame(reason="missing-fields")
    game_id: str = raw["id"]
    # The report trains standard chess from the start position. Chess960 also has an initialFen,
    # so the variant check comes first.
    if raw.get("variant") == "fromPosition":
        return SkippedGame(id=game_id, reason="from-position")
    if raw.get("variant") != "standard":
        return SkippedGame(id=game_id, reason="variant")
    if raw.get("initialFen") is not None:
        return SkippedGame(id=game_id, reason="from-position")
    if not raw.get("moves"):
        return SkippedGame(id=game_id, reason="no-moves")

    moves = _parse_moves(raw)
    if moves is None:
        return SkippedGame(id=game_id, reason="illegal-move")

    players = raw.get("players") or {}
    opening = raw.get("opening")
    division = raw.get("division") or {}
    clock = raw.get("clock")
    return Game(
        id=game_id,
        rated=raw.get("rated", False),
        speed=raw.get("speed", ""),
        perf=raw.get("perf", ""),
        created_at=raw.get("createdAt", 0),
        status=raw.get("status", ""),
        winner=raw.get("winner") or None,
        players=Players(white=_player(players.get("white")), black=_player(players.get("black"))),
        opening=Opening(opening["eco"], opening["name"], opening["ply"]) if opening else None,
        division=Division(middle=division.get("middle"), end=division.get("end")),
        clock=GameClock(clock["initial"] * 100, clock["increment"] * 100) if clock else None,
        moves=moves,
    )


# Returns None when a SAN is illegal. A half-parsed game would give wrong tags.
def _parse_moves(raw: dict[str, Any]) -> list[Move] | None:
    board = chess.Board()
    clocks: list[int] = raw.get("clocks") or []
    analysis: list[dict[str, int]] = raw.get("analysis") or []
    moves: list[Move] = []
    for ply, san in enumerate(raw["moves"].split(" ")):
        fen_before = board.fen()
        try:
            played = board.parse_san(san)
        except ValueError:
            return None
        board.push(played)
        color: Color = "white" if ply % 2 == 0 else "black"
        moves.append(
            Move(
                ply=ply,
                color=color,
                san=san,
                uci=played.uci(),
                fen_before=fen_before,
                # clocks[i] is the clock after ply i. Games that end without mate have one more
                # entry, the side to move's clock at the end. The PGN export test checks this.
                clock_after_cs=clocks[ply] if ply < len(clocks) else None,
                # analysis[i] is the eval after ply i. Lichess sends no entry after a mating move.
                eval_after=_to_eval(analysis[ply] if ply < len(analysis) else None),
            )
        )
    return moves


def _to_eval(entry: dict[str, int] | None) -> Eval | None:
    if entry is None:
        return None
    if entry.get("mate") is not None:
        return Mate(entry["mate"])
    if entry.get("eval") is not None:
        return Cp(entry["eval"])
    return None


def _player(raw: dict[str, Any] | None) -> Player:
    raw = raw or {}
    user = raw.get("user")
    return Player(
        user_id=user["id"] if user else None,
        name=user["name"] if user else None,
        rating=raw.get("rating"),
        ai_level=raw.get("aiLevel"),
    )
