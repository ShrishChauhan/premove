"""Item candidates from the user's moves and from Lichess puzzles.

Own-game sources split the user's errors without overlap where they can. A conversion
miss is checked first, so it never becomes a better-move or anything-here item too.
Every source sorts its items by (game id, ply), so a seeded session is reproducible.
"""

from collections.abc import Iterable, Sequence

import chess

from premove.sessions.types import Kind, MoveRow, PlannedItem, PuzzleRow
from premove_chess import mover_drop, side_to_move, win_chance

WINNING_MIN = 70
"""A mover's win chance of at least 70 is winning."""

DRAW_MIN = 35
DRAW_MAX = 65
"""A mover's win chance from 35 to 65 is a draw."""

LOST_MAX = 25
"""A mover's win chance of at most 25 is lost."""

CRITICAL_TAG = "criticality:critical"


def is_forcing(epd: str, uci: str) -> bool:
    """Tells whether a move captures, checks or promotes. Forcing moves are quicker to see."""
    board = chess.Board(epd)
    move = chess.Move.from_uci(uci)
    return board.is_capture(move) or board.gives_check(move) or move.promotion is not None


def is_conversion_miss(row: MoveRow) -> bool:
    """Tells whether the move threw away a result, in the mover's win chance.

    Winning (at least 70) to a draw or a loss (at most 65), or a draw (35 to 65) to a
    loss (at most 25). Only inaccuracies or worse count, so a tiny drop across a
    border is not a miss.
    """
    if row.error == "good":
        return False
    mover = side_to_move(row.epd)
    before = win_chance(row.eval_before, mover)
    after = win_chance(row.eval_after, "black" if mover == "white" else "white")
    if mover == "black":
        before, after = 100 - before, 100 - after
    from_win = before >= WINNING_MIN and after <= DRAW_MAX
    from_draw = DRAW_MIN <= before <= DRAW_MAX and after <= LOST_MAX
    return from_win or from_draw


def conversion_misses(moves: Iterable[MoveRow]) -> list[PlannedItem]:
    """Asks for the best move where the user threw away a win or a draw."""
    return [
        _own(row, "conversion", row.best_move_uci)
        for row in _sorted(moves)
        if is_conversion_miss(row)
    ]


def better_moves(moves: Iterable[MoveRow]) -> list[PlannedItem]:
    """Asks for the best move after mistakes and blunders whose best move is forcing."""
    return [
        _own(row, "better_move", row.best_move_uci)
        for row in _sorted(moves)
        if row.error in ("mistake", "blunder")
        and not is_conversion_miss(row)
        and is_forcing(row.epd, row.best_move_uci)
    ]


def anything_here(moves: Iterable[MoveRow]) -> list[PlannedItem]:
    """Asks for the quiet best move after inaccuracies or worse. No tactic is the lesson."""
    return [
        _own(row, "anything_here", row.best_move_uci)
        for row in _sorted(moves)
        if row.error != "good"
        and not is_conversion_miss(row)
        and not is_forcing(row.epd, row.best_move_uci)
    ]


def which_blunders(moves: Iterable[MoveRow]) -> list[PlannedItem]:
    """Asks which move is the blunder. The solution is the move the user played.

    The player (D5) shows the played move among the top engine moves.
    """
    return [
        _own(row, "which_blunder", row.move_uci) for row in _sorted(moves) if row.error == "blunder"
    ]


def last_game_moment(moves: Iterable[MoveRow]) -> PlannedItem | None:
    """Picks the warm-up: one moment from the user's newest game.

    In order: the error (inaccuracy or worse) with a forcing best move and the highest
    drop, so the session starts with a likely win. Else the worst error. Else the first
    critical move the user got right, asking for the played move. Drop ties go to the
    lowest ply.

    Returns:
        The moment as a core item, or None when the newest game has none of these.
    """
    rows = list(moves)
    if not rows:
        return None
    newest = max(rows, key=lambda row: (row.played_at, row.game_id)).game_id
    game = _sorted(row for row in rows if row.game_id == newest)
    errors = [row for row in game if row.error != "good"]
    forcing = [row for row in errors if is_forcing(row.epd, row.best_move_uci)]
    for pool in (forcing, errors):
        if pool:
            worst = max(pool, key=lambda row: (_drop(row), -row.ply))
            return _own(worst, _kind(worst.epd, worst.best_move_uci), worst.best_move_uci)
    for row in game:
        if CRITICAL_TAG in row.tags:
            return _own(row, _kind(row.epd, row.move_uci), row.move_uci)
    return None


def puzzle_item(puzzle: PuzzleRow) -> PlannedItem:
    """Turns a Lichess puzzle into an item.

    Lichess stores the position before the opponent's move. The item plays that move,
    so the user is to move in `epd`, and the solution is the rest of the line.
    """
    board = chess.Board(puzzle.fen)
    board.push_uci(puzzle.moves[0])
    return PlannedItem(
        role="core",
        kind="puzzle",
        source="lichess_puzzle",
        epd=board.epd(),
        solution_uci=puzzle.moves[1:],
        themes=puzzle.themes,
        puzzle_id=puzzle.puzzle_id,
        rating=puzzle.rating,
    )


def _sorted(moves: Iterable[MoveRow]) -> Sequence[MoveRow]:
    return sorted(moves, key=lambda row: (row.game_id, row.ply))


def _drop(row: MoveRow) -> float:
    return mover_drop(row.epd, row.eval_before, row.eval_after)


def _kind(epd: str, uci: str) -> Kind:
    return "better_move" if is_forcing(epd, uci) else "anything_here"


def _own(row: MoveRow, kind: Kind, solution: str) -> PlannedItem:
    return PlannedItem(
        role="core",
        kind=kind,
        source="user_game",
        epd=row.epd,
        solution_uci=(solution,),
        themes=row.tags,
        game_id=row.game_id,
        ply=row.ply,
    )
