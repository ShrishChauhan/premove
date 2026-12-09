"""Engine facts for one move: the input of the grounded coach (E7).

The engine is the source of truth. This module turns one position and one move into short
facts, each with an id (F1, F2, ...). The grounded pipeline gives only these facts to the
LLM. The template arm joins them as they are, with no LLM.

Reasoning facts (`REASON_KINDS`) say why a move helps: it saves a piece, attacks one, pins
one, opens a line, develops, allows castling or connects the rooks. Hanging, saved and
attacked pieces come from `relations`, which uses legal moves only (G1a). Code computes them
from the board alone, with no engine call, so the API builds the same facts as the eval.

An `Oracle` answers one question: the best eval and line of a position. `EngineOracle` asks
the product's Node Stockfish build. `DictOracle` answers from a dict, for tests.
"""

import itertools
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

import chess
import chess.engine

from premove_chess import BLUNDER_DROP, INACCURACY_DROP, MISTAKE_DROP, Color, Cp, Eval, Mate
from premove_chess.relations import discovered, hanging, pins, threatened
from premove_chess.themes import PIECE_VALUES, tag_line
from premove_chess.win_chance import mover_drop, win_chance

LINE_PLIES = 4
"""Plies of the engine line that the facts show and the material count follows."""
BEST_DROP = 2
"""A move that loses under this many points counts as the engine's best (`FLEXIBLE_GAP`)."""

REASON_KINDS = ("saves", "attacks", "pin", "discovered", "develops", "castling", "connects")
"""Fact kinds that say why a move helps. The claim check also counts `hanging`, `material`,
`mate` and `theme` as reasons."""
_START_MINORS = {
    chess.WHITE: chess.BB_B1 | chess.BB_G1 | chess.BB_C1 | chess.BB_F1,
    chess.BLACK: chess.BB_B8 | chess.BB_G8 | chess.BB_C8 | chess.BB_F8,
}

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


def saved(board: chess.Board, move: chess.Move) -> list[chess.Square]:
    """Squares of the mover's pieces that are threatened before the move and not after it."""
    after = board.copy(stack=False)
    after.push(move)
    still = {h.square for h in threatened(after, board.turn)}
    out = []
    for h in threatened(board, board.turn):
        now = move.to_square if h.square == move.from_square else h.square
        piece = after.piece_at(now)
        if piece is None or piece.color != board.turn or now in still:
            continue
        out.append(h.square)
    return out


def new_attacks(board: chess.Board, move: chess.Move) -> list[chess.Square]:
    """Enemy pieces, not the king, that the moved piece attacks after the move.

    Only targets the mover would win next move, or worth more than the moved piece, count.
    """
    if board.is_castling(move):
        return []
    after = board.copy(stack=False)
    after.push(move)
    mover = after.piece_type_at(move.to_square) or chess.PAWN
    loose = {h.square for h in threatened(after, not board.turn)}
    out = []
    for target in after.attacks(move.to_square):
        piece = after.piece_at(target)
        if piece is None or piece.color == board.turn or piece.piece_type == chess.KING:
            continue
        if target in loose or (PIECE_VALUES[piece.piece_type] > PIECE_VALUES[mover]):
            out.append(target)
    return out


def develops(board: chess.Board, move: chess.Move) -> bool:
    """A knight or bishop leaves its start square and its first rank."""
    first_rank = 0 if board.turn == chess.WHITE else 7
    return (
        board.piece_type_at(move.from_square) in (chess.KNIGHT, chess.BISHOP)
        and bool(_START_MINORS[board.turn] & chess.BB_SQUARES[move.from_square])
        and chess.square_rank(move.to_square) != first_rank
    )


def _castles(board: chess.Board, color: chess.Color) -> set[str]:
    """The castling sides `color` could play now, as kingside and queenside."""
    if board.turn != color:
        if board.is_check():
            return set()
        board = board.copy(stack=False)
        board.push(chess.Move.null())
    return {
        "kingside"
        if chess.square_file(m.to_square) > chess.square_file(m.from_square)
        else "queenside"
        for m in board.legal_moves
        if board.is_castling(m)
    }


def castling_gained(board: chess.Board, move: chess.Move) -> list[str]:
    """Castling sides the mover can play next move and could not play before it."""
    after = board.copy(stack=False)
    after.push(move)
    return sorted(_castles(after, board.turn) - _castles(board, board.turn))


def _connected_rooks(board: chess.Board, color: chess.Color) -> tuple[chess.Square, ...]:
    """Two rooks on their first rank with no piece between them, or ()."""
    rank = chess.BB_RANK_1 if color == chess.WHITE else chess.BB_RANK_8
    rooks = sorted(board.pieces(chess.ROOK, color) & chess.SquareSet(rank))
    for a, b in itertools.pairwise(rooks):
        if not chess.SquareSet(chess.between(a, b)) & board.occupied:
            return a, b
    return ()


def connects(board: chess.Board, move: chess.Move) -> tuple[chess.Square, ...]:
    """The mover's back-rank rooks that see each other after the move and not before."""
    after = board.copy(stack=False)
    after.push(move)
    if _connected_rooks(board, board.turn):
        return ()
    return _connected_rooks(after, board.turn)


def _reasons(board: chess.Board, move: chess.Move, san: str) -> list[tuple[str, str]]:
    """The reasoning facts of one move, in `REASON_KINDS` order."""
    side, other = _color(board.turn), _color(not board.turn)
    after = board.copy(stack=False)
    after.push(move)
    out = [
        (
            "saves",
            (
                f"{san} saves {side}'s {_piece_name(board, s)} on {chess.square_name(s)}, "
                "which was hanging."
            ),
        )
        for s in saved(board, move)
    ]
    to = chess.square_name(move.to_square)
    out += [
        (
            "attacks",
            (
                f"After {san}, the {_piece_name(after, move.to_square)} on {to} attacks "
                f"{other}'s {_piece_name(after, t)} on {chess.square_name(t)}."
            ),
        )
        for t in new_attacks(board, move)
    ]
    before_pins = set(pins(board))
    out += [
        (
            "pin",
            (
                f"After {san}, the {_piece_name(after, p.pinner)} on "
                f"{chess.square_name(p.pinner)} pins {other}'s {_piece_name(after, p.pinned)} "
                f"on {chess.square_name(p.pinned)} to the {_piece_name(after, p.behind)} on "
                f"{chess.square_name(p.behind)}."
            ),
        )
        for p in pins(after)
        if p.color != board.turn and p not in before_pins
    ]
    out += [
        (
            "discovered",
            (
                f"{san} opens the {_piece_name(after, d.slider)} on "
                f"{chess.square_name(d.slider)} onto {other}'s "
                f"{_piece_name(after, d.target)} on {chess.square_name(d.target)}."
            ),
        )
        for d in discovered(board, move)
    ]
    if develops(board, move):
        out.append(
            (
                "develops",
                (
                    f"{san} develops the {_piece_name(board, move.from_square)} "
                    f"from {chess.square_name(move.from_square)}."
                ),
            )
        )
    out += [
        ("castling", f"After {san}, {side} can castle {way} next move.")
        for way in castling_gained(board, move)
    ]
    rooks = connects(board, move)
    if rooks:
        a, b = (chess.square_name(s) for s in rooks)
        out.append(("connects", f"After {san}, {side}'s rooks on {a} and {b} are connected."))
    return out


def facts(fen: str, move_uci: str, oracle: Oracle) -> list[Fact]:
    """The facts for one move.

    Args:
        fen: The position before the move.
        move_uci: The played move.
        oracle: The engine.

    Returns:
        Facts in a fixed order, with ids F1, F2, ... Reasoning facts come after the hanging
        facts. The last one says the position is quiet when no tactic, material change or
        error stands out. A saved or attacked piece counts as a tactic.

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

    for h in hanging(after):
        name, piece = chess.square_name(h.square), chess.piece_name(h.piece)
        texts.append(("hanging", f"After {san}, {_color(h.color)}'s {piece} on {name} is hanging."))
        tactic = True

    reasons = _reasons(board, move, san)
    texts += reasons
    tactic = tactic or any(kind in ("saves", "attacks", "pin", "discovered") for kind, _ in reasons)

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
