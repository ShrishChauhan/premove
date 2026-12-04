"""Game types. A port of `packages/chess-core/src/types.ts`. Missing values are None."""

from dataclasses import dataclass, field
from typing import Literal

type Color = Literal["white", "black"]
"""A side of the board."""


@dataclass(frozen=True, slots=True)
class Cp:
    """An eval in centipawns, from White's point of view, as Lichess sends it."""

    cp: int


@dataclass(frozen=True, slots=True)
class Mate:
    """Moves to mate, from White's point of view. Negative when Black mates."""

    mate: int


type Eval = Cp | Mate
"""An engine evaluation from White's point of view."""


@dataclass(frozen=True, slots=True)
class Line:
    """One engine line: its first move and the eval from White's view."""

    uci: str
    eval: Eval


@dataclass(frozen=True, slots=True)
class Player:
    """One player of a game. Anonymous and AI players have no `user_id`.

    Attributes:
        user_id: Lichess user id, lowercase.
        name: Display name, in the case the user chose.
        rating: The player's rating.
        ai_level: Stockfish level when the player is the Lichess AI.
    """

    user_id: str | None = None
    name: str | None = None
    rating: int | None = None
    ai_level: int | None = None


@dataclass(frozen=True, slots=True)
class Move:
    """One ply of a game.

    Attributes:
        ply: 0-based. Ply 0 is White's first move.
        color: The mover.
        san: The move in SAN, as Lichess sends it.
        uci: From and to squares, plus the promotion piece. Castling is the king's move, `e1g1`.
        fen_before: The position before this move.
        clock_after_cs: The mover's clock after this move, in centiseconds. None without clocks.
        eval_after: The Lichess eval after this move. None when Lichess sent none.
    """

    ply: int
    color: Color
    san: str
    uci: str
    fen_before: str
    clock_after_cs: int | None = None
    eval_after: Eval | None = None


@dataclass(frozen=True, slots=True)
class Players:
    """Both players of a game."""

    white: Player
    black: Player


@dataclass(frozen=True, slots=True)
class Opening:
    """The Lichess opening of a game."""

    eco: str
    name: str
    ply: int


@dataclass(frozen=True, slots=True)
class Division:
    """First ply of the middlegame and the endgame, from Lichess. Either can be None."""

    middle: int | None = None
    end: int | None = None


@dataclass(frozen=True, slots=True)
class GameClock:
    """The clock setting of a game, in centiseconds."""

    initial_cs: int
    increment_cs: int


type Provider = Literal["lichess", "chesscom"]
"""The site a game comes from."""


@dataclass(frozen=True, slots=True)
class Game:
    """A parsed standard chess game from the Lichess export or a Chess.com archive.

    Attributes:
        id: The Lichess game id.
        rated: True for a rated game.
        speed: Lichess speed, for example `blitz` or `correspondence`.
        perf: The Lichess rating category.
        created_at: Unix time in milliseconds.
        status: How the game ended, for example `mate`, `resign` or `outoftime`.
        winner: None for a draw.
        players: Both players.
        opening: The Lichess opening. None when Lichess sent none.
        division: The Lichess division.
        clock: None for correspondence and unlimited games.
        moves: Every ply, in order.
        provider: The site the game comes from. The Chess.com parser sets `chesscom`.
    """

    id: str
    rated: bool
    speed: str
    perf: str
    created_at: int
    status: str
    players: Players
    division: Division
    moves: list[Move]
    winner: Color | None = None
    opening: Opening | None = None
    clock: GameClock | None = None
    provider: Provider = "lichess"


type SkipReason = Literal[
    "not-json", "missing-fields", "variant", "from-position", "illegal-move", "no-moves"
]
"""Why a line of the export did not become a `Game`."""


@dataclass(frozen=True, slots=True)
class SkippedGame:
    """A line of the export that the parser skipped."""

    reason: SkipReason
    id: str | None = None


@dataclass(frozen=True, slots=True)
class ParseResult:
    """The result of parsing one export."""

    games: list[Game] = field(default_factory=list)
    skipped: list[SkippedGame] = field(default_factory=list)
