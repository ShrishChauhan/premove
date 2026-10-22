"""Chess logic for the server. A Python port of `packages/chess-core`, checked by its fixtures."""

from premove_chess.parse import parse_game, parse_games
from premove_chess.players import user_color
from premove_chess.types import (
    Color,
    Cp,
    Division,
    Eval,
    Game,
    GameClock,
    Line,
    Mate,
    Move,
    Opening,
    ParseResult,
    Player,
    Players,
    SkippedGame,
    SkipReason,
)

__all__ = [
    "Color",
    "Cp",
    "Division",
    "Eval",
    "Game",
    "GameClock",
    "Line",
    "Mate",
    "Move",
    "Opening",
    "ParseResult",
    "Player",
    "Players",
    "SkipReason",
    "SkippedGame",
    "parse_game",
    "parse_games",
    "user_color",
]
