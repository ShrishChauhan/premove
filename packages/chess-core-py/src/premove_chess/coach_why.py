"""Threat and prevention facts, and the squares that certify a reason (G2e1).

Both come from null-move probes (design section 3.2):
- Threat: after the move, the mover moves again. Its best move is a threat when it is a
  capture or a check, gains at least `THREAT_MIN` points of win chance, and wins material or
  mates.
- Prevention: before the move, the opponent moves instead. Its threat by the same rule is
  stopped when it is illegal after the move, or no longer wins material or mates.

Every probe must agree at both depths. A position the oracle does not know gives no fact: the
API's dict oracle holds only the positions the browser searched.

A relation reason is a certified "because" edge when the threat lands on a square its claim
names, or the stopped threat starts or lands on one. This is the but-for test: without the
relation, the threat or the defence would not exist. The claim types match the judge's
`threat` and `prevents` checks, which share no code with this module.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import chess

from premove_chess import Color, Mate
from premove_chess.coach_facts import (
    LINE_PLIES,
    Analysis,
    Item,
    Oracle,
    evaluate,
    material_gain,
)
from premove_chess.win_chance import win_chance

THREAT_MIN = 10.0
"""A free move must gain this many points of win chance to count as a threat.

A threat must also be a capture or a check. Quiet threats disagreed with the judge on 4 of 6
misses in the v7 agreement run, so they are not stated."""


@dataclass(frozen=True)
class Why:
    """The probe facts of one move, their gains, and the squares that certify a reason."""

    items: list[Item] = field(default_factory=list)
    gains: dict[str, float] = field(default_factory=dict)
    squares: dict[str, frozenset[str]] = field(default_factory=dict)
    """Per probe kind, the squares that certify a relation reason."""


def _known(oracle: Oracle, fen: str) -> Analysis | None:
    try:
        return evaluate(oracle, fen)
    except KeyError:
        return None


def _chance(value: Any, board: chess.Board, color: chess.Color) -> float:
    """Win chance of `color` in a position with `board.turn` to move."""
    turn: Color = "white" if board.turn == chess.WHITE else "black"
    white = win_chance(value, turn)
    return white if color == chess.WHITE else 100 - white


def _wins(oracle: Oracle, board: chess.Board, move: chess.Move) -> bool | None:
    """Whether the side to move wins material or mates with `move`. None when unknown."""
    nxt = board.copy(stack=False)
    nxt.push(move)
    found = _known(oracle, nxt.fen())
    if found is None:
        return None
    value, reply = found
    if isinstance(value, Mate):
        winner = (not nxt.turn) if value.mate == 0 else value.mate > 0
        if winner == board.turn:
            return True
    return material_gain(board.fen(), [move.uci(), *reply[:LINE_PLIES]]) > 0


def _threat(oracles: Sequence[Oracle], board: chess.Board) -> tuple[chess.Move, float] | None:
    """The threat of the side not to move: its best move with a free turn, at every depth."""
    if board.is_check():
        return None
    passed = board.copy(stack=False)
    passed.push(chess.Move.null())
    moves, gains = set(), []
    for oracle in oracles:
        base, free = _known(oracle, board.fen()), _known(oracle, passed.fen())
        if base is None or free is None or not free[1]:
            return None
        move = chess.Move.from_uci(free[1][0])
        direct = passed.is_capture(move) or passed.gives_check(move)
        if move not in passed.legal_moves or not direct or not _wins(oracle, passed, move):
            return None
        moves.add(move)
        gains.append(_chance(free[0], passed, passed.turn) - _chance(base[0], board, passed.turn))
    if len(moves) != 1 or min(gains) < THREAT_MIN:
        return None
    return moves.pop(), min(gains)


def why(board: chess.Board, move: chess.Move, san: str, oracles: Sequence[Oracle]) -> Why:
    """Threat and prevention facts for `move`, checked at each oracle's depth."""
    after = board.copy(stack=False)
    after.push(move)
    side, other = ("White", "Black") if board.turn == chess.WHITE else ("Black", "White")
    items: list[Item] = []
    gains: dict[str, float] = {}
    squares: dict[str, frozenset[str]] = {}

    threat = _threat(oracles, after)
    if threat is not None:
        t, gain = threat
        passed = after.copy(stack=False)
        passed.push(chess.Move.null())
        t_san = passed.san(t)
        claim = {"type": "threat", "color": side.lower(), "move": t_san}
        items.append(("threat", f"After {san}, {side} threatens {t_san}.", claim))
        gains["threat"] = gain
        squares["threat"] = frozenset({chess.square_name(t.to_square)})

    stop = _threat(oracles, board)
    if stop is not None:
        y, gain = stop
        passed = board.copy(stack=False)
        passed.push(chess.Move.null())
        stopped = y not in after.legal_moves or all(_wins(o, after, y) is False for o in oracles)
        if stopped:
            y_san = passed.san(y)
            claim = {"type": "prevents", "color": other.lower(), "threat": y_san}
            items.append(("prevents", f"{san} stops {other}'s threat {y_san}.", claim))
            gains["prevents"] = gain
            squares["prevents"] = frozenset(
                {chess.square_name(y.from_square), chess.square_name(y.to_square)}
            )
    return Why(items, gains, squares)


def claim_squares(claim: Mapping[str, Any] | None) -> set[str]:
    """Every square a claim names, in any field."""
    out: set[str] = set()
    for value in (claim or {}).values():
        for v in value if isinstance(value, list) else [value]:
            if isinstance(v, str) and v in chess.SQUARE_NAMES:
                out.add(v)
    return out
