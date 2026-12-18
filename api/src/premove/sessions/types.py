"""Planner inputs and output. The store fills the inputs and saves the output (D4 part 3)."""

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Literal
from uuid import UUID

from premove_chess import ErrorClass, Eval
from premove_chess.slide_ideas import SlideIdea

if TYPE_CHECKING:
    from premove.sessions.slide_mix import SlideShare

type Role = Literal["warm_up", "core", "stretch", "close"]
"""The item's place in the session."""

type Kind = Literal[
    "better_move", "which_blunder", "anything_here", "conversion", "puzzle", "review"
]
"""The question the item asks."""

type Focus = Literal["conversion", "better_move", "which_blunder", "anything_here"]
"""The training focus. Same names as the own-game kinds."""

type Source = Literal["user_game", "lichess_puzzle"]
"""Where the position comes from. Same values as `items.source`."""


@dataclass(frozen=True, slots=True)
class MoveRow:
    """One analyzed move of the user, from `move_analysis`.

    Attributes:
        game_id: The game.
        played_at: When the game was played.
        ply: The move's ply, as stored.
        epd: The position before the move. Its side to move is the user.
        move_uci: The move the user played.
        best_move_uci: The engine's best move in `epd`.
        eval_before: The best eval before the move, from White's view.
        eval_after: The eval after the played move, from White's view.
        error: The stored classification.
        tags: The stored tags, such as `phase:endgame` or `motif:hangs-piece`.
        line: The engine's best line in `epd`, in UCI, as uploaded. Only its first move is checked.
    """

    game_id: UUID
    played_at: datetime
    ply: int
    epd: str
    move_uci: str
    best_move_uci: str
    eval_before: Eval
    eval_after: Eval
    error: ErrorClass
    tags: tuple[str, ...] = ()
    line: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class PuzzleRow:
    """A Lichess puzzle. `fen` is before the opponent's move, which is `moves[0]`.

    `elo` is the stored item rating (row G8), None until a user's first try rated it.
    """

    puzzle_id: str
    fen: str
    moves: tuple[str, ...]
    rating: int
    themes: tuple[str, ...] = ()
    elo: float | None = None

    @property
    def strength(self) -> float:
        """The rating the planner uses: the stored item rating, else the puzzle rating."""
        return float(self.rating) if self.elo is None else self.elo


@dataclass(frozen=True, slots=True)
class SolvedItem:
    """An item the user solved before. The close item and the return item reuse one."""

    item_id: UUID
    source: Source
    epd: str
    solution_uci: tuple[str, ...]
    last_solved_at: datetime


@dataclass(frozen=True, slots=True)
class DueRetest:
    """A theme card due for a re-test (row G9) and its sibling puzzles, best first.

    `seed_epd` and `seed_puzzle_id` name the missed item, so the re-test never shows its board.
    """

    theme: str
    seed_epd: str
    seed_puzzle_id: str | None
    siblings: tuple[PuzzleRow, ...]


@dataclass(frozen=True, slots=True)
class PlannerInput:
    """Everything the planner reads for one user.

    Attributes:
        moves: The user's analyzed moves.
        game_ratings: The user's game ratings, newest game first.
        puzzles: A puzzle pool the store fetched near the target ratings.
        elo_offset: What rated attempts taught on top of the game-rating prior (row G8).
        success: The core success target, the user's G8 arm. The default is the middle arm.
        solved: Items the user solved before.
        returning: Items solved at hint step 3 and due to return, oldest first.
        used_puzzle_ids: Puzzles the user already saw. The planner skips them.
        focus: The agreed training focus, or None. It steers the core items.
        left_off: Tomorrow's item from the last end card (design row D18). It opens the session.
        retests: Theme cards due for a re-test, earliest due first (row G9).
        slide: The worst move of a slow slide, unused and unsolved (c8 PR 4). The daily build
            clears it unless the flag is on and the user is in the G14 slide arm.
        mix: The user's slide share (c9 shape D). It splits the own-game slots between
            positional and tactical sources. The daily build clears it unless the flag is on
            and the user is in the G15 mix arm.
    """

    moves: tuple[MoveRow, ...] = ()
    game_ratings: tuple[int, ...] = ()
    puzzles: tuple[PuzzleRow, ...] = ()
    elo_offset: float = 0.0
    success: float = 0.8
    solved: tuple[SolvedItem, ...] = ()
    returning: tuple[SolvedItem, ...] = ()
    used_puzzle_ids: frozenset[str] = frozenset()
    focus: Focus | None = None
    left_off: "PlannedItem | None" = None
    retests: tuple[DueRetest, ...] = ()
    slide: "PlannedItem | None" = None
    mix: "SlideShare | None" = None


@dataclass(frozen=True, slots=True)
class PlannedItem:
    """One item of the planned session.

    Attributes:
        role: The item's place in the session.
        kind: The question the item asks.
        source: Where the position comes from.
        epd: The position the user sees. The user is to move.
        solution_uci: The expected move, then the rest of the line for puzzles.
        themes: Our tags for own-game items, Lichess themes for puzzles.
        game_id: The origin game, for own-game items.
        ply: The origin ply, for own-game items.
        puzzle_id: The Lichess puzzle, for puzzles.
        rating: The puzzle rating, for puzzles.
        item_id: Set only when the item reuses an existing item (the close item).
        slide_idea: What went wrong over the slow slide, for slide items (c12c).
    """

    role: Role
    kind: Kind
    source: Source
    epd: str
    solution_uci: tuple[str, ...]
    themes: tuple[str, ...] = ()
    game_id: UUID | None = None
    ply: int | None = None
    puzzle_id: str | None = None
    rating: int | None = None
    item_id: UUID | None = None
    slide_idea: SlideIdea | None = None
