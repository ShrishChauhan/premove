"""Engine facts for one move, built on the server from the browser's engine output.

The API never runs an engine. It recomputes every board fact itself and trusts the browser
only for the eval and the best line, as the session player already does. The facts come from
`premove_chess.coach_facts`, the same code the coach eval scored.
"""

from collections.abc import Sequence

import chess

from premove.coach.schemas import ExplainRequest
from premove_chess.coach_facts import DictOracle, Fact, facts


class InvalidRequest(ValueError):
    """The request names an illegal position, move or line. The message holds no position."""


def _board(fen: str) -> chess.Board:
    try:
        board = chess.Board(fen)
    except ValueError:
        raise InvalidRequest("fen is not a valid position") from None
    if not board.is_valid():
        raise InvalidRequest("fen is not a legal position")
    return board


def _play(board: chess.Board, uci: str, what: str) -> None:
    move = chess.Move.from_uci(uci)
    if move not in board.legal_moves:
        raise InvalidRequest(f"{what} is not legal in its position")
    board.push(move)


def _check_line(board: chess.Board, pv: Sequence[str]) -> None:
    line = board.copy(stack=False)
    for uci in pv:
        _play(line, uci, "pv")


def build_facts(request: ExplainRequest) -> list[Fact]:
    """The facts for the request's move.

    Raises:
        InvalidRequest: The FEN, the move or a pv is not legal.
    """
    board = _board(request.fen)
    fen = board.fen()
    after = board.copy(stack=False)
    _play(after, request.move_uci, "move_uci")
    _check_line(board, request.before.pv)
    _check_line(after, request.after.pv)
    oracle = DictOracle(
        {
            fen: (request.before.value, list(request.before.pv)),
            after.fen(): (request.after.value, list(request.after.pv)),
        }
    )
    return facts(fen, request.move_uci, oracle)
