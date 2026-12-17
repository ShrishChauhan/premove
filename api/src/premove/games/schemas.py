"""Body of the analysis upload: engine output and move facts from the browser (ADR 0014).

Position, move and clock never come from here. The server replays the stored game for them.
"""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from premove.profile.router import UciMove
from premove_chess import Center, ClockBucket, Criticality, ErrorClass, Motif, Phase, TimeUse

ENGINE_SHA256 = "ccb130d7ff29408531c47d859a49f91d59d4f482d05a53eb1a3231a4f624c91a"
"""SHA-256 of the Stockfish lite single `.js` file the browser runs.

`web/lib/engine/engine.json` holds the same value. An API test compares the two, and
`web/scripts/copy-engine.mjs` checks the npm file against that JSON.
"""

MAX_UPLOAD_MOVES = 300
MAX_PV_MOVES = 20


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SearchSettings(_Strict):
    """The engine search behind every line. Only the fixed settings are accepted (ADR 0014)."""

    nodes: Literal[10000]
    multipv: Literal[2]
    # Pydantic accepts a constant here. mypy wants a literal value, so the ignore stays.
    engine_sha256: Literal[ENGINE_SHA256]  # type: ignore[valid-type]


class CpEval(_Strict):
    """An eval in centipawns, from White's view."""

    kind: Literal["cp"]
    cp: int


class MateEval(_Strict):
    """Moves to mate, from White's view. Negative when Black mates. 0 after a mating move."""

    kind: Literal["mate"]
    mate: int


type UploadEval = Annotated[CpEval | MateEval, Field(discriminator="kind")]
"""An engine eval, the same shape as chess-core `Eval` with a `kind` tag."""


class EngineLine(_Strict):
    """One engine line before the move: its eval and principal variation in UCI."""

    eval: UploadEval
    pv: list[UciMove] = Field(min_length=1, max_length=MAX_PV_MOVES)


class UploadFacts(_Strict):
    """The chess-core move facts of one move. Stored as the classification and tags."""

    # The played move can score above the engine's best line at the shallow search, so the
    # drop can be negative. The API does not store it, so the range only bounds the value.
    drop: float = Field(ge=-100, le=100)
    error_class: ErrorClass
    missed_mate: bool
    phase: Phase
    center: Center
    motifs: list[Motif] = Field(max_length=2)
    clock_bucket: ClockBucket | None = None
    criticality: Criticality | None = None
    time_use: TimeUse | None = None


class UploadMove(_Strict):
    """The browser's analysis of one of the user's moves."""

    # 0-based, as chess-core counts. The stored row uses ply + 1.
    ply: int = Field(ge=0)
    eval_after: UploadEval
    lines: list[EngineLine] = Field(min_length=1, max_length=2)
    facts: UploadFacts


class AnalysisUpload(_Strict):
    """Body of `POST /games/{game_id}/analysis`.

    `moves` may be empty: a game that ends before the middlegame has no moves to analyze.
    The upload still marks it analyzed, so it leaves the pending list.
    """

    search: SearchSettings
    moves: list[UploadMove] = Field(max_length=MAX_UPLOAD_MOVES)


class UploadResult(BaseModel):
    """Answer to an analysis upload. `stored` is False when the game was analyzed before."""

    game_id: UUID
    stored: bool
    moves: int


MAX_IMPORT_LINES = 200
# One export line can reach about 50 KB with clocks and evals.
MAX_LINE_CHARS = 64 * 1024


class ImportPlan(BaseModel):
    """What the browser asks Lichess or Chess.com for before an import upload."""

    # The username for the export or archive URL.
    username: str
    # Fetch games from this instant, in Unix ms. Null on the first import.
    since_ms: int | None
    # Fetch at most this many games: 100 on the first import, 200 later.
    max: int


class ImportUpload(_Strict):
    """Raw games fetched by the browser, one JSON game per line, from Lichess or Chess.com."""

    lines: Annotated[
        list[Annotated[str, Field(max_length=MAX_LINE_CHARS)]],
        Field(max_length=MAX_IMPORT_LINES),
    ]


class ImportResult(BaseModel):
    """What one import upload stored."""

    # Games the account did not have before.
    new_games: int
    # Lines the server could not use: bad JSON, unfinished, not the owner's, or repeated.
    skipped: int


Provider = Literal["lichess", "chesscom"]
"""A site a user links games from."""


class LinkedAccountOut(BaseModel):
    """One site account linked to the user."""

    provider: Provider
    # In the case the user typed or Lichess sent.
    username: str


class ChesscomLink(_Strict):
    """A Chess.com username to link. The server checks only its format, not that it exists."""

    username: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{3,25}$")]


class MoveTile(BaseModel):
    """One analyzed owner move in a game strip (design row D22).

    `seam` names the seam that mends this move, or is null. It stays null for every tile
    while the user's arm shows plain tiles.
    """

    ply: int
    move_number: int
    san: str
    seam: UUID | None


class GameStrip(BaseModel):
    """One analyzed game with its strip of move tiles, in ply order."""

    id: UUID
    played_at: datetime
    speed: str
    # The account owner's side and result.
    color: Literal["white", "black"]
    result: Literal["win", "loss", "draw"]
    tiles: list[MoveTile]


class SeamMoment(BaseModel):
    """One side of a seam. `fen` is the position after the move, for a read-only board."""

    game_id: UUID
    played_at: datetime
    speed: str
    ply: int
    move_number: int
    move_uci: str
    fen: str
    # The receipt line, kept as it read when the seam was found.
    text: str


class Seam(BaseModel):
    """A Not yet moment and the later Held moment in a rated game that mends it."""

    id: UUID
    piece: str
    missed: SeamMoment
    held: SeamMoment


class LossReviewOffer(BaseModel):
    """A review of the user's newest game, a loss (row G13). `POST /sessions/loss-review` builds it."""

    game_id: UUID


class StripsAnswer(BaseModel):
    """Answer of `GET /games/strips`.

    `shown` is false for the plain arm inside its 4-week trial. Then no tile names a seam
    and `seams` is empty. `review` offers a loss review on the first page, or is null.
    """

    shown: bool
    games: list[GameStrip]
    seams: list[Seam]
    review: LossReviewOffer | None = None
