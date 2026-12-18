"""Slide items (c8 PR 4, arm G14): one own-game item from the worst move of a slow slide.

A slow slide loses win chance over several quiet own moves with no mistake
(`premove_chess.slides`). Its worst move is the one with the largest drop between the best
move and the played move. The item asks for the best move there. Its idea, when one of the
trusted rules holds (`premove_chess.slide_ideas`), stays for after the answer (c12c).
"""

import hashlib
from collections import defaultdict
from collections.abc import Iterable, Mapping
from typing import Literal
from uuid import UUID

from premove.sessions.candidates import is_forcing
from premove.sessions.schemas import TodaySession
from premove.sessions.types import MoveRow, PlannedItem
from premove_chess import mover_drop, side_to_move, win_chance
from premove_chess.slide_ideas import IdeaMove, SlideIdea, slide_idea
from premove_chess.slides import OwnMove, Slide, find_slides

type SlideArm = Literal["slide", "control"]

EVENT = "slide_item"
"""Logged per daily build with a candidate, in both arms and with the flag off."""


def slide_arm(user_id: UUID) -> SlideArm:
    """The user's arm. SHA-256 gives the same arm in every process."""
    digest = hashlib.sha256(f"g14/{user_id}".encode()).digest()
    return "slide" if digest[0] % 2 == 0 else "control"


def slide_items(moves: Iterable[MoveRow]) -> list[PlannedItem]:
    """Gives one item per slow slide in the user's games: the slide's worst own move.

    Each game's moves split into runs of consecutive own plies, so no slide spans a gap.
    A worst move the user played as the engine's best move gives no item.

    Args:
        moves: The owner's analyzed moves, unfiltered, in any order.

    Returns:
        Core items asking for the best move. Newest game first, then the larger drop, then
        the lower ply.
    """
    found: list[tuple[MoveRow, float, SlideIdea | None]] = []
    for run, slides in _slides(moves):
        by_ply = {row.ply: row for row in run}
        for slide in slides:
            worst = by_ply[slide.worst_ply]
            if slide.worst_drop > 0 and worst.move_uci != worst.best_move_uci:
                found.append((worst, slide.worst_drop, _idea(run, slide)))
    found.sort(key=lambda f: (-f[0].played_at.timestamp(), -f[1], f[0].ply))
    return [_item(row, idea) for row, _, idea in found]


def with_ideas[S: TodaySession](session: S, ideas: Mapping[UUID, SlideIdea | None]) -> S:
    """A copy of the session with the idea on each slide item. The close item keeps None."""
    items = [
        item.model_copy(update={"slide_idea": idea})
        if item.role != "close" and (idea := ideas.get(item.item_id))
        else item
        for item in session.items
    ]
    return session.model_copy(update={"items": items})


def without_ideas[S: TodaySession](session: S) -> S:
    """A copy of the session with no slide idea, for the flag off."""
    items = [item.model_copy(update={"slide_idea": None}) for item in session.items]
    return session.model_copy(update={"items": items})


def slide_games(moves: Iterable[MoveRow]) -> set[UUID]:
    """The games with one slow slide or more, in runs as `slide_items` splits them."""
    return {run[0].game_id for run, slides in _slides(moves) if slides}


def _slides(moves: Iterable[MoveRow]) -> list[tuple[list[MoveRow], list[Slide]]]:
    """Each run of consecutive own plies per game, with its slides."""
    games: defaultdict[UUID, list[MoveRow]] = defaultdict(list)
    for row in moves:
        games[row.game_id].append(row)
    out: list[tuple[list[MoveRow], list[Slide]]] = []
    for rows in games.values():
        rows.sort(key=lambda row: row.ply)
        out.extend((run, find_slides([_own_move(row) for row in run])) for run in _runs(rows))
    return out


def _runs(rows: list[MoveRow]) -> list[list[MoveRow]]:
    runs: list[list[MoveRow]] = []
    for row in rows:
        if runs and row.ply == runs[-1][-1].ply + 2:
            runs[-1].append(row)
        else:
            runs.append([row])
    return runs


def _own_move(row: MoveRow) -> OwnMove:
    mover = side_to_move(row.epd)
    white = win_chance(row.eval_before, mover)
    win = white if mover == "white" else 100 - white
    return OwnMove(row.ply, row.epd, win, mover_drop(row.epd, row.eval_before, row.eval_after))


def _idea(run: list[MoveRow], slide: Slide) -> SlideIdea | None:
    """The slide's idea. None when an uploaded engine line does not replay."""
    moves = [
        IdeaMove(own.fen, row.move_uci, own.drop, row.line)
        for row in run
        if slide.first_ply <= row.ply <= slide.last_ply
        for own in [_own_move(row)]
    ]
    try:
        return slide_idea(moves, slide.end_fen)
    except ValueError:
        return None


def _item(row: MoveRow, idea: SlideIdea | None) -> PlannedItem:
    forcing = is_forcing(row.epd, row.best_move_uci)
    return PlannedItem(
        role="core",
        kind="better_move" if forcing else "anything_here",
        source="user_game",
        epd=row.epd,
        solution_uci=(row.best_move_uci,),
        themes=row.tags,
        game_id=row.game_id,
        ply=row.ply,
        slide_idea=idea,
    )
