"""Positional reasons for the coach: guards, trades, the bishop pair, open files, follow-ups (c16g).

Each detector passed a test on study moves of authors kept back for it. The reasons state board
facts, or facts the engine confirms at every depth. Only good moves get them: `coach_plan` drops
every fact that does not speak against a mistake or blunder.
"""

from collections.abc import Sequence

import chess

from premove_chess.coach_facts import Item, Oracle
from premove_chess.coach_why import _chance, _known
from premove_chess.concepts import rooks_on_open_files
from premove_chess.guards import guarded, proven
from premove_chess.next_idea import Search, next_idea
from premove_chess.trades import TRADE_VALUES, Trade, pair_change, trades

NEW_KINDS = ("guards", "trade", "bishop_pair", "open_file", "next")
"""Fact kinds of this module, in the order the coach states them.

On draft accounts an author names the idea on 30% of the guards, 45% of the trades, 16% of the
bishop pair facts and 10% of the open files."""


class _Unknown(Exception):
    """The oracle does not hold a position. No fact follows from it."""


def _on(board: chess.Board, square: chess.Square) -> str:
    piece = board.piece_type_at(square)
    return f"{chess.piece_name(piece or chess.PAWN)} on {chess.square_name(square)}"


def _proven(
    board: chess.Board, move: chess.Move, square: chess.Square, oracles: Sequence[Oracle]
) -> bool:
    def confirms(oracle: Oracle) -> bool:
        def chance(position: chess.Board) -> float:
            if position.is_checkmate():
                return 0.0 if position.turn != board.turn else 100.0
            known = _known(oracle, position.fen())
            if known is None:
                raise _Unknown
            return _chance(known[0], position, not board.turn)

        try:
            return proven(board, move, square, chance)
        except _Unknown:
            return False

    return bool(oracles) and all(confirms(o) for o in oracles)


def _guards(
    board: chess.Board, move: chess.Move, san: str, side: str, oracles: Sequence[Oracle]
) -> list[Item]:
    to = chess.square_name(move.to_square)
    return [
        (
            "guards",
            f"{san} defends {side}'s {_on(board, s)}.",
            {"type": "defends", "square": to, "target": chess.square_name(s), "when": "after"},
        )
        for s in guarded(board, move)
        if _proven(board, move, s, oracles)
    ]


def _trade_text(trade: Trade, san: str, side: str, other: str) -> str:
    ours, theirs = chess.piece_name(trade.ours), chess.piece_name(trade.theirs)
    if trade.kind == "takes":
        return f"{san} trades {side}'s {ours} for {other}'s {theirs}."
    if trade.kind == "offers":
        return f"{san} offers to trade {side}'s {ours} for {other}'s {theirs}."
    where = chess.square_name(trade.square)
    return f"After {san}, {side} can trade {ours}s on {where}."


def _trades(board: chess.Board, move: chess.Move, san: str, side: str, other: str) -> list[Item]:
    """The trade of the most valuable men. One is enough for a sentence."""
    found = trades(board, move)
    if not found:
        return []
    best = max(found, key=lambda t: TRADE_VALUES[t.ours])
    claim = {"type": "purpose", "purpose": "trades"}
    return [("trade", _trade_text(best, san, side, other), claim)]


def _pair(board: chess.Board, move: chess.Move, san: str, side: str, other: str) -> list[Item]:
    text = {
        "takes_their_pair": f"{san} takes one of {other}'s two bishops. {side} keeps both.",
        "gives_our_pair": f"{san} gives up one of {side}'s two bishops for a knight.",
        "only_we_have_pair": f"After {san}, only {side} has two bishops.",
        None: "",
    }[pair_change(board, move)]
    return [("bishop_pair", text, {"type": "purpose", "purpose": "bishop_pair"})] if text else []


def _open_file(board: chess.Board, move: chess.Move, san: str, side: str) -> list[Item]:
    """A quiet rook move to an open file it was not on."""
    start, to = move.from_square, move.to_square
    if board.is_capture(move) or chess.square_file(start) == chess.square_file(to):
        return []
    if board.piece_type_at(start) != chess.ROOK or board.is_check():
        return []
    after = board.copy(stack=False)
    after.push(move)
    if not any(r.square == to and r.open for r in rooks_on_open_files(after)):
        return []
    name = chess.FILE_NAMES[chess.square_file(to)]
    text = f"{san} puts {side}'s rook on the open {name}-file."
    return [("open_file", text, {"type": "purpose", "purpose": "open_file"})]


def _next(
    board: chess.Board, move: chess.Move, san: str, side: str, oracles: Sequence[Oracle]
) -> list[Item]:
    def search(oracle: Oracle) -> Search:
        def run(position: chess.Board) -> tuple[float, chess.Move | None]:
            known = _known(oracle, position.fen())
            if known is None:
                raise _Unknown
            value, line = known
            best = chess.Move.from_uci(line[0]) if line else None
            return _chance(value, position, board.turn), best

        return run

    try:
        idea = next_idea(board, move, [search(o) for o in oracles])
    except _Unknown:
        return []
    if idea is None:
        return []
    claim = {"type": "purpose", "purpose": "next", "follow": idea.san}
    return [("next", f"After {san}, {side} can follow up with {idea.san}.", claim)]


def positional_reasons(
    board: chess.Board, move: chess.Move, san: str, oracles: Sequence[Oracle], alone: bool
) -> list[Item]:
    """The reasons of `NEW_KINDS` for a move, in that order.

    Args:
        board: The position before the move.
        move: A legal move of the side to move.
        san: The move in SAN.
        oracles: The engine at each depth. A position one of them does not hold gives no fact.
        alone: No sharper reason was found. Only then is the follow-up stated: it exists after
            most moves, so it says little beside a sharper reason.
    """
    side, other = ("White", "Black") if board.turn == chess.WHITE else ("Black", "White")
    out = _guards(board, move, san, side, oracles)
    out += _trades(board, move, san, side, other)
    out += _pair(board, move, san, side, other)
    out += _open_file(board, move, san, side)
    if alone and not out:
        out = _next(board, move, san, side, oracles)
    return out
