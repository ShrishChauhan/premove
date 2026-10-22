"""The user moves to analyze. A port of `packages/chess-core/src/analysis-jobs.ts`."""

from dataclasses import dataclass

import chess

from premove_chess.types import Color, Eval, Game

DEFAULT_MIDDLEGAME_PLY = 20
"""The first ply to analyze when Lichess sends no middlegame ply."""


@dataclass(frozen=True, slots=True)
class LichessEvals:
    """Lichess evals before and after a move, from White's view."""

    before: Eval
    after: Eval


@dataclass(frozen=True, slots=True)
class AnalysisJob:
    """One user move that the report needs evals for.

    Attributes:
        game_id: The Lichess game id.
        ply: The move's ply.
        uci: The move the user played, in UCI notation.
        fen_before: The position before the move.
        fen_after: The position after the move.
        lichess: Lichess evals before and after the move. When set, the move needs no engine.
    """

    game_id: str
    ply: int
    uci: str
    fen_before: str
    fen_after: str
    lichess: LichessEvals | None = None


def analysis_jobs(game: Game, color: Color) -> list[AnalysisJob]:
    """Lists the user's moves from the middlegame on, with the positions the engine needs.

    Args:
        game: A parsed game.
        color: The user's color in this game.

    Returns:
        One job per user move, in ply order.
    """
    middle = game.division.middle
    start = middle if middle is not None else DEFAULT_MIDDLEGAME_PLY
    jobs: list[AnalysisJob] = []
    for move in game.moves:
        if move.color != color or move.ply < start:
            continue
        has_next = move.ply + 1 < len(game.moves)
        fen_after = (
            game.moves[move.ply + 1].fen_before if has_next else _play(move.fen_before, move.uci)
        )
        # Lichess evals are the evals after each ply, so the eval before this move is the previous
        # one. Ply 0 has none: Python moves[-1] would be the last move.
        before = game.moves[move.ply - 1].eval_after if move.ply >= 1 else None
        lichess = (
            LichessEvals(before, move.eval_after)
            if before is not None and move.eval_after is not None
            else None
        )
        jobs.append(AnalysisJob(game.id, move.ply, move.uci, move.fen_before, fen_after, lichess))
    return jobs


def _play(fen: str, uci: str) -> str:
    board = chess.Board(fen)
    board.push_uci(uci)
    return board.fen()
