"""Builders for the session planner tests. Every position is legal and has both kings."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import chess

from premove.sessions.types import MoveRow, PuzzleRow, RatedAttempt
from premove_chess import Cp, ErrorClass, Eval

T0 = datetime(2026, 11, 1, tzinfo=UTC)
EVEN = Cp(0)
DOWN_100 = Cp(-100)
GAME_A = UUID(int=1)
GAME_B = UUID(int=2)
GAME_C = UUID(int=3)

# White to move. Best f3e5 is a capture. f1c4 and b1c3 are quiet.
CAPTURE = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq -"
# White to move. Best f1b5 gives check. No capture exists.
CHECK = "rnbqkbnr/ppp2ppp/3p4/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq -"
# White to move. Best a7a8q promotes.
PROMOTION = "8/P7/8/8/8/8/k7/4K3 w - -"
# Black to move. Best e5d4 is a capture. g8f6 is quiet.
BLACK_CAPTURE = "r1bqkbnr/pppp1ppp/2n5/4p3/3PP3/5N2/PPP2PPP/RNBQKB1R b KQkq -"
# White to move, for extra own-game rows: (epd, played move, best move).
WHITE_POSITIONS = (
    ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq -", "a2a3", "e2e4"),
    ("4k3/8/8/8/8/8/4P3/4K3 w - -", "e1d1", "e2e4"),
    ("4k3/8/8/8/8/8/3P4/4K3 w - -", "e1f1", "d2d4"),
    ("4k3/8/8/8/8/8/5P2/4K3 w - -", "e1d2", "f2f4"),
)


def at(minutes: int) -> datetime:
    return T0 + timedelta(minutes=minutes)


def row(
    *,
    epd: str = CAPTURE,
    move: str = "f1c4",
    best: str = "f3e5",
    before: Eval = EVEN,
    after: Eval = DOWN_100,
    error: ErrorClass = "mistake",
    tags: tuple[str, ...] = (),
    game: UUID = GAME_A,
    ply: int = 5,
    played_at: datetime = T0,
) -> MoveRow:
    return MoveRow(
        game_id=game,
        played_at=played_at,
        ply=ply,
        epd=epd,
        move_uci=move,
        best_move_uci=best,
        eval_before=before,
        eval_after=after,
        error=error,
        tags=tags,
    )


def attempt(rating: int, correct: bool, minutes: int) -> RatedAttempt:
    return RatedAttempt(rating=rating, correct=correct, created_at=at(minutes))


def puzzle_pool(ratings: list[int]) -> tuple[PuzzleRow, ...]:
    """One puzzle per rating. Puzzle i starts from the initial position with White's i-th move."""
    start = chess.Board()
    first_moves = sorted(start.legal_moves, key=lambda m: m.uci())
    pool = []
    for index, rating in enumerate(ratings):
        board = start.copy()
        board.push(first_moves[index])
        reply = min(board.legal_moves, key=lambda m: m.uci())
        pool.append(
            PuzzleRow(
                puzzle_id=f"p{index:02d}",
                fen=start.fen(),
                moves=(first_moves[index].uci(), reply.uci()),
                rating=rating,
                themes=(),
            )
        )
    return tuple(pool)


def conversion_rows(count: int) -> tuple[MoveRow, ...]:
    """Conversion misses in game C, older than games A and B. White goes from 75 to 59."""
    return tuple(
        row(
            epd=epd,
            move=move,
            best=best,
            before=Cp(300),
            after=Cp(100),
            game=GAME_C,
            ply=11 + 2 * i,
        )
        for i, (epd, move, best) in enumerate(WHITE_POSITIONS[:count])
    )
