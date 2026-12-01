"""Engine facts for one move: the input of the grounded coach (E7).

The engine is the source of truth. This module turns one position and one move into short
facts, each with an id (F1, F2, ...). The grounded pipeline gives only these facts to the
LLM. The template arm joins them as they are, with no LLM.

An `Oracle` answers one question: the best eval and line of a position. `EngineOracle` asks
the product's Node Stockfish build. `DictOracle` answers from a dict, for tests.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

import chess
import chess.engine

from premove_chess import BLUNDER_DROP, INACCURACY_DROP, MISTAKE_DROP, Color, Cp, Eval, Mate
from premove_chess import hanging_pieces as _hanging
from premove_chess.themes import PIECE_VALUES, tag_line
from premove_chess.win_chance import mover_drop, win_chance

LINE_PLIES = 4
"""Plies of the engine line that the facts show and the material count follows."""
BEST_DROP = 2
"""A move that loses under this many points counts as the engine's best (`FLEXIBLE_GAP`)."""

type Analysis = tuple[Eval, list[str]]
"""The best eval from White's view and the best line in UCI."""


class Oracle(Protocol):
    """The engine as the facts and the judge need it."""

    def analyse(self, fen: str) -> Analysis:
        """The best eval and line of a position that is not game over."""
        ...


class DictOracle:
    """Answers from a dict keyed by FEN. For tests."""

    def __init__(self, rows: Mapping[str, Analysis]) -> None:
        """Keep a copy of the rows."""
        self.rows = dict(rows)

    def analyse(self, fen: str) -> Analysis:
        """The row for this FEN."""
        return self.rows[fen]


class EngineOracle:
    """Asks a python-chess engine with a fixed node count. Caches by FEN."""

    def __init__(self, engine: Any, nodes: int) -> None:
        """Wrap a started engine."""
        self.engine, self.nodes = engine, nodes
        self.cache: dict[str, Analysis] = {}

    def analyse(self, fen: str) -> Analysis:
        """Search once per FEN, then answer from the cache."""
        if fen not in self.cache:
            info = self.engine.analyse(
                chess.Board(fen), chess.engine.Limit(nodes=self.nodes), game=object()
            )
            white = info["score"].white()
            mate = white.mate()
            value: Eval = Mate(mate) if mate is not None else Cp(int(white.score()))
            self.cache[fen] = (value, [m.uci() for m in info.get("pv", [])])
        return self.cache[fen]


def evaluate(oracle: Oracle, fen: str) -> Analysis:
    """The oracle's answer, or the result itself when the game is over."""
    board = chess.Board(fen)
    if board.is_checkmate():
        return Mate(0), []
    if board.is_game_over():
        return Cp(0), []
    return oracle.analyse(fen)


@dataclass(frozen=True)
class Fact:
    """One engine fact. `id` is F1, F2, ..."""

    id: str
    kind: str
    text: str


def _color(turn: chess.Color) -> str:
    return "White" if turn == chess.WHITE else "Black"


def _move(board: chess.Board, uci: str) -> chess.Move:
    try:
        move = chess.Move.from_uci(uci)
    except ValueError:
        move = chess.Move.null()
    if not move or not board.is_legal(move):
        raise ValueError("illegal move")
    return move


def san_line(board: chess.Board, line: Sequence[str]) -> list[str]:
    """SAN of the legal prefix of a UCI line. The board is not changed."""
    board = board.copy(stack=False)
    out = []
    for uci in line:
        try:
            move = _move(board, uci)
        except ValueError:
            break
        out.append(board.san(move))
        board.push(move)
    return out


def material(board: chess.Board, color: chess.Color) -> int:
    """Material of one side in pawns, without the king."""
    return sum(
        int(PIECE_VALUES[p.piece_type])
        for p in board.piece_map().values()
        if p.color == color and p.piece_type != chess.KING
    )


def material_gain(fen: str, line: Sequence[str]) -> int:
    """The mover's material balance change, in pawns, after the legal prefix of a line."""
    board = chess.Board(fen)
    mover = board.turn
    start = material(board, mover) - material(board, not mover)
    for uci in line:
        try:
            board.push(_move(board, uci))
        except ValueError:
            break
    return material(board, mover) - material(board, not mover) - start


def quality(drop: float) -> str:
    """The error class of a drop, with the `move_tags` thresholds."""
    if drop >= BLUNDER_DROP:
        return "blunder"
    if drop >= MISTAKE_DROP:
        return "mistake"
    return "inaccuracy" if drop >= INACCURACY_DROP else "good"


def _piece_name(board: chess.Board, square: chess.Square) -> str:
    return chess.piece_name(board.piece_type_at(square) or chess.PAWN)


def facts(fen: str, move_uci: str, oracle: Oracle) -> list[Fact]:
    """The facts for one move.

    Args:
        fen: The position before the move.
        move_uci: The played move.
        oracle: The engine.

    Returns:
        Facts in a fixed order, with ids F1, F2, ... The last one says the position is quiet
        when no tactic, material change or error stands out.

    Raises:
        ValueError: The move is not legal. The message holds no position.
    """
    board = chess.Board(fen)
    move = _move(board, move_uci)
    side, other = _color(board.turn), _color(not board.turn)
    san = board.san(move)
    texts: list[tuple[str, str]] = [("move", f"{side} plays {san}.")]
    best_eval, best_line = evaluate(oracle, fen)
    after = board.copy(stack=False)
    after.push(move)
    after_eval, reply = evaluate(oracle, after.fen())
    drop = mover_drop(fen, best_eval, after_eval)
    tactic = False

    if after.is_checkmate():
        texts.append(("mate", f"{san} is checkmate."))
        tactic = True
    elif board.gives_check(move):
        texts.append(("check", f"{san} gives check."))
        tactic = True
    if board.is_capture(move):
        taken = "pawn" if board.is_en_passant(move) else _piece_name(board, move.to_square)
        texts.append(
            ("capture", f"{san} captures a {taken} on {chess.square_name(move.to_square)}.")
        )
        tactic = True

    if not best_line or drop < BEST_DROP:
        texts.append(("best", f"{san} is the engine's best move."))
    else:
        best_san = san_line(board, best_line[:1])
        if best_san:
            texts.append(("best", f"The engine's best move is {best_san[0]}."))
    grade = quality(drop)
    if grade != "good":
        tactic = True
    mover_color: Color = "white" if board.turn == chess.WHITE else "black"
    before = win_chance(best_eval, mover_color)
    now = win_chance(after_eval, "black" if mover_color == "white" else "white")
    if mover_color == "black":
        before, now = 100 - before, 100 - now
    article = "an" if grade == "inaccuracy" else "a"
    cost = max(0, round(before - now))
    noun = "move" if grade == "good" else ""
    texts.append(
        (
            "quality",
            f"{san} is {article} {grade} {noun}".rstrip()
            + f". It costs {side} {cost} {'point' if cost == 1 else 'points'} of win chance.",
        )
    )
    texts.append(("eval", f"After {san}, {side}'s win chance is {now:.0f}%."))

    if isinstance(after_eval, Mate) and after_eval.mate != 0:
        winner = "White" if after_eval.mate > 0 else "Black"
        texts.append(("mate", f"After {san}, {winner} mates in {abs(after_eval.mate)}."))
        tactic = True
    reply_san = san_line(after, reply[:LINE_PLIES])
    if reply_san:
        texts.append(("line", f"The engine line after {san} is {' '.join(reply_san)}."))
    line = [move_uci, *reply[:LINE_PLIES]]
    gain = material_gain(fen, line)
    if gain:
        verb = "wins" if gain > 0 else "loses"
        texts.append(("material", f"In that line, {side} {verb} {abs(gain)} pawns of material."))
        tactic = True

    for turn in (board.turn, not board.turn):
        color: Color = "white" if turn == chess.WHITE else "black"
        for name in _hanging(after.fen(), color):
            square = chess.parse_square(name)
            texts.append(
                (
                    "hanging",
                    (
                        f"After {san}, {_color(turn)}'s {_piece_name(after, square)} on {name} "
                        "is hanging."
                    ),
                )
            )
            tactic = True

    try:
        themes = sorted(tag_line(board, line))
    except ValueError:
        themes = []
    for theme in themes:
        texts.append(("theme", f"The line after {san} contains the theme {theme}."))
        tactic = True

    if not tactic:
        texts.append(
            ("quiet", f"No tactic stands out for {side} or {other}. The position is quiet.")
        )
    return [Fact(f"F{i}", kind, text) for i, (kind, text) in enumerate(texts, 1)]


def template_text(found: Sequence[Fact]) -> str:
    """The template arm: every fact, in order, with no LLM."""
    return " ".join(f.text for f in found)
