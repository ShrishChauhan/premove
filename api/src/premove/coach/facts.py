"""Engine facts for one move, built on the server from the browser's engine output.

The API never runs an engine. It recomputes every board fact itself and trusts the browser
only for evals and best lines, as the session player already does. That includes the probe
positions and forbid probes behind threat and refutation facts (G2e3a). The facts come from
`premove_chess.coach_facts`, the same code the coach eval scored.
"""

from collections.abc import Sequence

import chess

from premove.coach.schemas import ExplainRequest
from premove_chess.coach_facts import Analysis, DictOracle, Fact, facts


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
    rows = {
        fen: (request.before.value, list(request.before.pv)),
        after.fen(): (request.after.value, list(request.after.pv)),
    }
    for p in request.positions:
        board_p = _board(p.fen)
        _check_line(board_p, p.pv)
        rows[board_p.fen()] = (p.value, list(p.pv))
    without = {}
    for f in request.forbids:
        board_f = _board(f.fen)
        if chess.Move.from_uci(f.move) not in board_f.legal_moves or f.pv[:1] == [f.move]:
            raise InvalidRequest("a forbid probe names an illegal move or plays it")
        _check_line(board_f, f.pv)
        without[(_key(board_f.fen()), f.move)] = (f.value, list(f.pv))
    oracle = PositionOracle({_key(k): v for k, v in rows.items()}, without)
    return facts(fen, request.move_uci, oracle)


def _key(fen: str) -> str:
    """A position without its move counters. Browser null-move FENs count moves differently."""
    return " ".join(fen.split()[:4])


class PositionOracle(DictOracle):
    """A dict oracle keyed by position, so move counters never miss a row."""

    def analyse(self, fen: str) -> Analysis:
        """The row for this position."""
        return super().analyse(_key(fen))

    def analyse_without(self, fen: str, uci: str) -> Analysis:
        """The forbid row for this position and move."""
        return super().analyse_without(_key(fen), uci)
