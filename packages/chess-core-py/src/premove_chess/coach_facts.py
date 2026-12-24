"""Engine facts for one move: the input of the grounded coach (E7).

The engine is the source of truth. This module turns one position and one move into short
facts, each with an id (F1, F2, ...). The grounded pipeline gives only these facts to the
LLM. The template arm joins them as they are, with no LLM.

Reasoning facts (`REASON_KINDS`) say why a move helps: it saves a piece, attacks one, pins
one, opens a line, develops, allows castling or connects the rooks. Hanging, saved and
attacked pieces come from `relations`, which uses legal moves only (G1a). Code computes them
from the board alone, with no engine call, so the API builds the same facts as the eval.
Threat and prevention facts need null-move probes (`coach_why`, G2e1). A position the oracle
does not know gives none.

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
from premove_chess.coach_grade import BEST_GAP, grade_text
from premove_chess.relations import (
    batteries,
    blocks,
    discovered,
    forks,
    hanging,
    overloaded,
    pins,
    skewers,
    sole_defenders,
    threatened,
)
from premove_chess.tablebase import Outcome, Tablebase, flip, probe
from premove_chess.themes import PIECE_VALUES, tag_line
from premove_chess.win_chance import mover_drop, win_chance

LINE_PLIES = 4
"""Plies of the engine line that the facts show and the material count follows."""
LASTING_PLIES = 7
"""A material gain must be the same this many plies into the line (c13d). On 732 fresh moves
that cut wrong material claims from 12.8% to 5.4%, against a depth 20 search."""
MIN_GAIN = 2
"""The smallest material gain, in pawns, the coach states (c15a)."""
GAIN_FIT = 0.75
"""The share of a gain the eval must show (c15a). With `MIN_GAIN`, 2 of 279 claims were wrong
on 4,400 fresh positions, against a depth 20 search. The lasting gain alone was wrong on 15.7%."""
BEST_DROP = 2
"""A move that loses under this many points counts as the engine's best (`FLEXIBLE_GAP`)."""
EVAL_AGREE = 5
"""Two depths agree on an eval when the win chances are at most this many points apart."""

REASON_KINDS = (
    "saves",
    "attacks",
    "pin",
    "discovered",
    "fork",
    "skewer",
    "battery",
    "overloaded",
    "sole_defender",
    "blocks",
    "develops",
    "castling",
    "connects",
    "poison",
    "castles",
    "guards",
    "stops",
    "tempo",
    "trade",
    "avoids_trade",
    "unpins",
    "support",
    "support_piece",
    "centre",
    "push",
    "passer",
    "press",
    "diagonal",
    "lever",
    "luft",
    "outpost",
    "seventh",
    "bishop_pair",
    "open_file",
    "half_open",
    "space",
    "opens_file",
    "regroups",
    "doubles",
    "next",
    "cover",
    "own_doubled",
)
"""Fact kinds that say why a move helps. The claim check also counts `hanging`, `material`,
`mate` and `theme` as reasons."""
CERTAIN_KINDS = ("mate", "material", "result", "threat", "prevents", "refutes")
"""Fact kinds that are certified reasons by their own evidence: the engine line, the
tablebase or a probe (G2e1)."""
TACTIC_REASONS = (
    "saves",
    "attacks",
    "pin",
    "discovered",
    "fork",
    "skewer",
    "overloaded",
    "sole_defender",
    "blocks",
)
"""Reason kinds that count as a tactic, so the position is not called quiet."""
SOFT_REASONS = ("battery", "develops", "castling", "connects")
"""Reason kinds too mild to stand beside a cost of the move (c16g)."""
HELD_KINDS: tuple[str, ...] = ("hanging",)
"""Fact kinds whose agreement with their judge check is under 98% (G2a2). Never stated.

Hanging: 80.0% (24 of 30) on eval positions (`ml/data/coach-eval/agreement-v4.json`). Saves is
free since the engine confirms the man was lost (`really_saved`). Prevents is free since it
counts the lasting gain of the stopped move: 98.2% (108 of 110) on study moves.
"""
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


class ForbidOracle(Protocol):
    """An engine that can also search without one move: the forbid probe (G2e2)."""

    def analyse(self, fen: str) -> Analysis:
        """The best eval and line of a position that is not game over."""
        ...

    def analyse_without(self, fen: str, uci: str) -> Analysis:
        """The best eval and line when the move `uci` may not be played."""
        ...


class DictOracle:
    """Answers from a dict keyed by FEN. For tests and the API."""

    def __init__(
        self,
        rows: Mapping[str, Analysis],
        without: Mapping[tuple[str, str], Analysis] | None = None,
    ) -> None:
        """Keep a copy of the rows, and of the forbid rows keyed by (FEN, move)."""
        self.rows = dict(rows)
        self.without = dict(without or {})

    def analyse(self, fen: str) -> Analysis:
        """The row for this FEN."""
        return self.rows[fen]

    def analyse_without(self, fen: str, uci: str) -> Analysis:
        """The forbid row for this FEN and move. KeyError when there is none."""
        return self.without[(fen, uci)]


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

    def analyse_without(self, fen: str, uci: str) -> Analysis:
        """The forbid probe: search the other legal moves only. Cached by FEN and move."""
        key = f"{fen}|{uci}"
        if key not in self.cache:
            board = chess.Board(fen)
            others = [m for m in board.legal_moves if m.uci() != uci]
            info = self.engine.analyse(
                board, chess.engine.Limit(nodes=self.nodes), root_moves=others, game=object()
            )
            white = info["score"].white()
            mate = white.mate()
            value: Eval = Mate(mate) if mate is not None else Cp(int(white.score()))
            self.cache[key] = (value, [m.uci() for m in info.get("pv", [])])
        return self.cache[key]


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
    """One engine fact. `id` is F1, F2, ...

    `claim` is the typed claim the judge would extract from the text (G2a2), for relation and
    reason facts. The agreement check verifies it with no LLM. None for the other kinds.
    """

    id: str
    kind: str
    text: str
    claim: Mapping[str, Any] | None = None
    impact: float = 0.0
    """Win-chance points at stake, for engine facts (G2d): the move's cost, a mate, the
    material, the result change or the eval's distance from level. `coach_plan` scores the
    relation facts."""
    because: bool = False
    """A certified reason (G2e1): an engine outcome, a probe fact, or a relation the threat or
    the stopped threat runs through. Only these may back "because" in an answer."""
    against: bool = False
    """Speaks against the move: a mistake or blunder grade, a refutation, material lost, a piece
    the reply takes, a mate for the other side or a worse exact result."""


def stake(pawns: float) -> float:
    """Pawns of material as win-chance points above level."""
    return win_chance(Cp(round(100 * pawns)), "white") - 50


type Item = tuple[str, str] | tuple[str, str, Mapping[str, Any]]
"""A fact before its id: kind, text and, for relation facts, the typed claim."""
_AFTER = {"when": "after"}


def _n(square: chess.Square) -> str:
    return chess.square_name(square)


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


def settled_line(fen: str, line: Sequence[str], plies: int = LINE_PLIES + 1) -> list[str] | None:
    """The first `plies` moves of a line, then on while the next move is a capture.

    None when the line stops on a capture that can be taken back: the trade is not over, so
    the material count there would mislead.
    """
    board = chess.Board(fen)
    out: list[str] = []
    last: chess.Move | None = None
    for uci in line:
        try:
            move = _move(board, uci)
        except ValueError:
            break
        capture = board.is_capture(move)
        if len(out) >= plies and not capture:
            return out
        board.push(move)
        out.append(uci)
        last = move if capture else None
    if last is not None and any(
        m.to_square == last.to_square for m in board.generate_legal_captures()
    ):
        return None
    return out


def lasting_gain(fen: str, line: Sequence[str]) -> int | None:
    """The mover's material gain once the trade is over, or None when it does not last."""
    early = settled_line(fen, line)
    late = settled_line(fen, line, LASTING_PLIES)
    if early is None or late is None:
        return None
    gain = material_gain(fen, early)
    return gain if gain == material_gain(fen, late) else None


def fits_eval(board: chess.Board, gain: int, after_eval: Eval) -> bool:
    """Whether a material gain is large enough to state and the eval after the move agrees.

    The eval must move from the material balance before the move toward the gain, by
    `GAIN_FIT` of it or more. One pawn often comes back later, so it never counts.
    """
    if abs(gain) < MIN_GAIN:
        return False
    sign = 1 if board.turn == chess.WHITE else -1
    if isinstance(after_eval, Mate):
        return after_eval.mate * sign * gain > 0
    balance = material(board, board.turn) - material(board, not board.turn)
    moved = after_eval.cp * sign / 100 - balance
    return moved * (1 if gain > 0 else -1) >= GAIN_FIT * abs(gain)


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


def _on(board: chess.Board, square: chess.Square) -> str:
    return f"{_piece_name(board, square)} on {chess.square_name(square)}"


def _map_reasons(board: chess.Board, after: chess.Board, move: chess.Move, san: str) -> list[Item]:
    """Relation-map facts (G2a1) for relations the move creates."""
    side, other = _color(board.turn), _color(not board.turn)
    to = move.to_square
    out: list[Item] = [
        (
            "fork",
            f"After {san}, the {_on(after, f.square)} forks {other}'s "
            + " and ".join(_on(after, t) for t in f.targets)
            + ".",
            {"type": "fork", "square": _n(f.square), "targets": [_n(t) for t in f.targets]}
            | _AFTER,
        )
        for f in forks(after)
        if f.square == to and f.color == board.turn
    ]
    out += [
        (
            "skewer",
            (
                f"After {san}, the {_on(after, k.slider)} skewers {other}'s "
                f"{_on(after, k.front)} to the {_on(after, k.behind)}."
            ),
            {
                "type": "skewer",
                "slider": _n(k.slider),
                "front": _n(k.front),
                "behind": _n(k.behind),
            }
            | _AFTER,
        )
        for k in skewers(after)
        if k.color != board.turn and k not in set(skewers(board))
    ]
    for b in batteries(after):
        if b.color != board.turn or b in set(batteries(board)):
            continue
        a, c = (b.second, b.first) if b.first == to else (b.first, b.second)
        out.append(
            (
                "battery",
                f"After {san}, {side}'s {_on(after, a)} and {_on(after, c)} form a battery.",
                {"type": "battery", "pieces": [_n(a), _n(c)]} | _AFTER,
            )
        )
    loaded = [o for o in overloaded(after) if o.color != board.turn]
    out += [
        (
            "overloaded",
            f"After {san}, {other}'s {_on(after, o.square)} is the only defender of the "
            + " and the ".join(_on(after, t) for t in o.targets)
            + ".",
            {"type": "overloaded", "square": _n(o.square), "targets": [_n(t) for t in o.targets]}
            | _AFTER,
        )
        for o in loaded
        if o not in set(overloaded(board))
    ]
    covered = {t for o in loaded for t in o.targets}
    out += [
        (
            "sole_defender",
            (
                f"After {san}, {other}'s {_on(after, d.defender)} is the only defender of the "
                f"{_on(after, d.target)}."
            ),
            {"type": "sole_defender", "defender": _n(d.defender), "target": _n(d.target)} | _AFTER,
        )
        for d in sole_defenders(after)
        if d.color != board.turn and d.target not in covered and d.target in after.attacks(to)
    ]
    out += [
        (
            "blocks",
            f"{san} blocks the {_on(board, b.slider)} from {side}'s {_on(board, b.target)}.",
            {"type": "blocks", "slider": _n(b.slider), "target": _n(b.target)},
        )
        for b in blocks(board, move)
    ]
    return out


def _claimed(item: Item) -> chess.Square:
    """The square that the claim of an item names."""
    claim = item[2] if len(item) == 3 else {}
    return chess.parse_square(str(claim["square"]))


def _reasons(board: chess.Board, move: chess.Move, san: str) -> list[Item]:
    """The reasoning facts of one move, in `REASON_KINDS` order."""
    side, other = _color(board.turn), _color(not board.turn)
    after = board.copy(stack=False)
    after.push(move)
    out: list[Item] = [
        (
            "saves",
            f"{san} saves {side}'s {_on(board, s)}, which was hanging.",
            {"type": "hanging", "square": _n(s), "when": "before"},
        )
        for s in saved(board, move)
    ]
    to = move.to_square
    out += [
        (
            "attacks",
            f"After {san}, the {_on(after, to)} attacks {other}'s {_on(after, t)}.",
            {"type": "attacks", "square": _n(to), "target": _n(t)} | _AFTER,
        )
        for t in new_attacks(board, move)
    ]
    before_pins = set(pins(board))
    out += [
        (
            "pin",
            (
                f"After {san}, the {_on(after, p.pinner)} pins {other}'s {_on(after, p.pinned)} "
                f"to the {_on(after, p.behind)}."
            ),
            {
                "type": "pin",
                "pinner": _n(p.pinner),
                "pinned": _n(p.pinned),
                "behind": _n(p.behind),
            }
            | _AFTER,
        )
        for p in pins(after)
        if p.color != board.turn and p not in before_pins
    ]
    out += [
        (
            "discovered",
            f"{san} opens the {_on(after, d.slider)} onto {other}'s {_on(after, d.target)}.",
            {"type": "discovered", "slider": _n(d.slider), "target": _n(d.target)},
        )
        for d in discovered(board, move)
    ]
    out += _map_reasons(board, after, move, san)
    if develops(board, move):
        out.append(
            (
                "develops",
                (
                    f"{san} develops the {_piece_name(board, move.from_square)} "
                    f"from {_n(move.from_square)}."
                ),
                {"type": "purpose", "purpose": "develops"},
            )
        )
    out += [
        (
            "castling",
            f"After {san}, {side} can castle {way} next move.",
            {"type": "purpose", "purpose": "prepares_castling"},
        )
        for way in castling_gained(board, move)
    ]
    rooks = connects(board, move)
    if rooks:
        a, b = (_n(s) for s in rooks)
        out.append(
            (
                "connects",
                f"After {san}, {side}'s rooks on {a} and {b} are connected.",
                {"type": "purpose", "purpose": "connects_rooks"},
            )
        )
    return out


@dataclass(frozen=True)
class _View:
    """What one engine depth says about the move."""

    best_line: list[str]
    reply: list[str]
    after_eval: Eval
    drop: float
    now: float
    """The mover's win chance after the move."""
    cost: int


def _view(oracle: Oracle, board: chess.Board, after: chess.Board) -> _View:
    fen = board.fen()
    best_eval, best_line = evaluate(oracle, fen)
    after_eval, reply = evaluate(oracle, after.fen())
    mover: Color = "white" if board.turn == chess.WHITE else "black"
    before = win_chance(best_eval, mover)
    now = win_chance(after_eval, "black" if mover == "white" else "white")
    if mover == "black":
        before, now = 100 - before, 100 - now
    drop = mover_drop(fen, best_eval, after_eval)
    return _View(best_line, reply, after_eval, drop, now, max(0, round(before - now)))


def _gap(oracle: Oracle, board: chess.Board, played: chess.Move, view: _View) -> float | None:
    """How far the best move beats the second best, for the mover. None when unknown."""
    if board.legal_moves.count() == 1:
        return 100.0
    best = chess.Move.from_uci(view.best_line[0])
    after = board.copy(stack=False)
    after.push(best)
    forbid = getattr(oracle, "analyse_without", None)
    if forbid is None:
        return None
    white = board.turn == chess.WHITE
    try:
        second = win_chance(forbid(board.fen(), best.uci())[0], "white" if white else "black")
        if best == played:
            return view.now - (second if white else 100 - second)
        top = win_chance(evaluate(oracle, after.fen())[0], "black" if white else "white")
    except KeyError:
        return None
    return top - second if white else second - top


def _best(
    board: chess.Board, played: chess.Move, views: Sequence[tuple[Oracle, _View]]
) -> str | None:
    """The best-move sentence, when every depth picks the same clear best move (c27)."""
    firsts = {v.best_line[0] if v.best_line else None for _, v in views}
    first = firsts.pop()
    if firsts or first is None:
        return None
    # A move the engine ranks first must also cost nothing, and the reverse.
    if all(v.drop < BEST_DROP for _, v in views) != (first == played.uci()):
        return None
    gaps = [_gap(oracle, board, played, view) for oracle, view in views]
    if any(gap is None or gap < BEST_GAP for gap in gaps):
        return None
    best = board.san(chess.Move.from_uci(first))
    if first == played.uci():
        return f"{best} is the engine's best move."
    return f"The engine's best move is {best}."


def _shared(a: Sequence[str], b: Sequence[str]) -> list[str]:
    """The common first moves of two lines."""
    out = []
    for x, y in zip(a, b, strict=False):
        if x != y:
            break
        out.append(x)
    return out


def _themes(board: chess.Board, line: list[str]) -> frozenset[str]:
    try:
        return tag_line(board, line)
    except ValueError:
        return frozenset()


_STATES: dict[Outcome, str] = {"win": "winning", "draw": "drawn", "loss": "losing"}


def _exact(board: chess.Board, san: str, now: Outcome, before: Outcome | None) -> list[Item]:
    """Tablebase facts (G2b): the exact result after the move, and the change it makes.

    `now` and `before` are the mover's outcomes with best play after and before the move.
    """
    side = _color(board.turn)
    color = side.lower()
    if now == "draw":
        said = f"After {san}, the position is a draw with best play."
    else:
        said = f"After {san}, {side} {'wins' if now == 'win' else 'loses'} with best play."
    out: list[Item] = [("eval", said, {"type": "eval", "color": color, "state": _STATES[now]})]
    if before is not None and before != now:
        out.append(
            (
                "result",
                f"{san} turns {side}'s {before} into a {now}.",
                {"type": "result", "color": color, "from": before, "to": now},
            )
        )
    return out


def facts(
    fen: str,
    move_uci: str,
    oracle: Oracle,
    deep: Oracle | None = None,
    tablebase: Tablebase | None = None,
    held: Sequence[str] | None = None,
    missed: bool = True,
) -> list[Fact]:
    """The facts for one move.

    Args:
        fen: The position before the move.
        move_uci: The played move.
        oracle: The engine.
        deep: A deeper engine (G1b). Each engine fact is then stated only when both depths
            agree: the same clear best move, the same grade, win chances within
            `EVAL_AGREE` points, the same mate, and only the shared plies of the line. Board
            facts never need it. Without it, one depth is trusted, as the API does.
        tablebase: Exact outcomes (G2b). When it knows the position after the move, the eval
            fact states the result with best play instead of a win chance, and a `result`
            fact says when the move changes the result.
        held: Fact kinds never stated. Default `HELD_KINDS`. The calibration passes none.
        missed: Name the better move after a mistake. The best move itself is checked with
            False, so an engine that calls every move bad cannot recurse.

    Returns:
        Facts in a fixed order, with ids F1, F2, ... Reasoning facts come after the hanging
        facts. The last one says the position is quiet when no tactic, material change or
        error stands out at either depth. A saved or attacked piece counts as a tactic.

    Raises:
        ValueError: The move is not legal. The message holds no position.
    """
    board = chess.Board(fen)
    move = _move(board, move_uci)
    side, other = _color(board.turn), _color(not board.turn)
    san = board.san(move)
    texts: list[Item] = [("move", f"{side} plays {san}.")]
    after = board.copy(stack=False)
    after.push(move)
    near = _view(oracle, board, after)
    far = near if deep is None else _view(deep, board, after)
    tactic = False
    impacts: dict[str, float] = {"mate": 100.0}
    against = {"refutes", "hanging", "missed"}

    if after.is_checkmate():
        texts.append(("mate", f"{san} is checkmate."))
        tactic = True
    elif board.gives_check(move):
        texts.append(("check", f"{san} gives check."))
        tactic = True
    if board.is_capture(move):
        taken = "pawn" if board.is_en_passant(move) else _piece_name(board, move.to_square)
        kind = chess.PAWN if board.is_en_passant(move) else board.piece_type_at(move.to_square)
        impacts["capture"] = stake(PIECE_VALUES.get(kind or chess.PAWN, 1))
        texts.append(
            ("capture", f"{san} captures a {taken} on {chess.square_name(move.to_square)}.")
        )
        tactic = True

    views = [(oracle, near)] if deep is None else [(oracle, near), (deep, far)]
    best = _best(board, move, views)
    if best is not None:
        texts.append(("best", best))
    grade = quality(far.drop)
    if grade != "good" or quality(near.drop) != "good":
        tactic = True
    graded = grade_text(san, side, (near.drop, far.drop))
    if graded is not None:
        texts.append(("quality", graded))
    exact = probe(tablebase, after)
    if exact is not None:
        now, before = flip(exact), probe(tablebase, board)
        texts += _exact(board, san, now, before)
        score = {"win": 100.0, "draw": 50.0, "loss": 0.0}
        impacts["eval"] = abs(score[now] - 50)
        impacts["result"] = abs(score[now] - score[before]) if before else 0.0
        if before and score[now] < score[before]:
            against.add("result")
    elif abs(far.now - near.now) <= EVAL_AGREE:
        impacts["eval"] = abs(far.now - 50)
        texts.append(("eval", f"After {san}, {side}'s win chance is {far.now:.0f}%."))

    mate = far.after_eval
    if isinstance(mate, Mate) and mate.mate != 0:
        tactic = True
        if mate == near.after_eval:
            winner = "White" if mate.mate > 0 else "Black"
            if winner == other:
                against.add("mate")
            texts.append(("mate", f"After {san}, {winner} mates in {abs(mate.mate)}."))
    elif isinstance(near.after_eval, Mate) and near.after_eval.mate != 0:
        tactic = True
    trades = [settled_line(fen, [move_uci, *v.reply]) for v in (near, far)]
    ends = [LINE_PLIES if t is None else len(t) - 1 for t in trades]
    reply_san = san_line(after, _shared(near.reply[: ends[0]], far.reply[: ends[1]]))
    if reply_san:
        texts.append(("line", f"The engine line after {san} is {' '.join(reply_san)}."))
    lines = [[move_uci, *v.reply[:LINE_PLIES]] for v in (near, far)]
    gains = {lasting_gain(fen, [move_uci, *v.reply]) for v in (near, far)}
    if gains != {0}:
        tactic = True
    impacts["quality"] = float(far.cost)
    gain = gains.pop() if len(gains) == 1 else None
    if gain and fits_eval(board, gain, far.after_eval):
        impacts["material"] = stake(abs(gain))
        verb = "wins" if gain > 0 else "loses"
        if gain < 0:
            against.add("material")
        texts.append(("material", f"In that line, {side} {verb} {abs(gain)} pawns of material."))

    # A piece hangs only when the engine's reply takes it, at both depths (G2a2).
    first = _shared(near.reply[:1], far.reply[:1])
    took = chess.Move.from_uci(first[0]).to_square if first else None
    for h in hanging(after):
        tactic = True
        if h.square != took:
            continue
        name, piece = chess.square_name(h.square), chess.piece_name(h.piece)
        texts.append(
            (
                "hanging",
                f"After {san}, {_color(h.color)}'s {piece} on {name} is hanging.",
                {"type": "hanging", "square": name, "when": "after"},
            )
        )

    from premove_chess.coach_why import claim_squares, really_saved, why

    oracles = [o for o in (oracle, deep) if o is not None]
    reasons = [
        r
        for r in _reasons(board, move, san)
        if r[0] != "saves" or really_saved(board, move, _claimed(r), oracles)
    ]
    texts += reasons
    tactic = tactic or any(r[0] in TACTIC_REASONS for r in reasons)

    bad = grade == quality(near.drop) and grade in ("mistake", "blunder")
    if bad:
        against.add("quality")
    probes = why(board, move, san, [o for o in (oracle, deep) if o is not None], bad)
    texts += probes.items
    impacts |= probes.gains
    tactic = tactic or bool(probes.items)
    from premove_chess.coach_reasons import positional_reasons

    top_move = _shared(near.best_line[:1], far.best_line[:1])
    if missed and bad and top_move:
        from premove_chess.missed import missed_chance

        same = {r[0] for r in (*reasons, *positional_reasons(board, move, san, oracles, False))}
        best_move = chess.Move.from_uci(top_move[0])
        chance = missed_chance(fen, best_move, same, far.cost, oracle, deep, tablebase)
        if chance is not None:
            texts.append(chance[0])
            impacts["missed"] = chance[1]
    if grade == "good" and quality(near.drop) == "good":
        alone = not probes.items and all(r[0] in SOFT_REASONS for r in reasons)
        positional = positional_reasons(board, move, san, oracles, alone)
        if any(item[0] == "prevents" for item in probes.items):
            positional = [item for item in positional if item[0] != "stops"]
        threats = {i[2]["move"] for i in probes.items if len(i) == 3 and i[0] == "threat"}
        positional = [
            item
            for item in positional
            if item[0] != "next" or len(item) < 3 or item[2]["follow"] not in threats
        ]
        texts += positional
        tactic = tactic or any(t[0] in ("guards", "poison") for t in positional)

    near_themes, far_themes = (_themes(board, line) for line in lines)
    if near_themes or far_themes:
        tactic = True
    for theme in sorted(near_themes & far_themes):
        texts.append(("theme", f"The line after {san} contains the theme {theme}."))

    if not tactic:
        texts.append(
            ("quiet", f"No tactic stands out for {side} or {other}. The position is quiet.")
        )
    hold = HELD_KINDS if held is None else held
    kept = [t for t in texts if t[0] not in hold]
    # A held probe kind certifies nothing (G2e1).
    stated = {k: v for k, v in probes.squares.items() if k not in hold}
    marks = frozenset().union(*stated.values())
    top = max((probes.gains[k] for k in stated), default=0.0)
    out = []
    for i, t in enumerate(kept, 1):
        claim = t[2] if len(t) == 3 else None
        through = t[0] in REASON_KINDS and bool(claim_squares(claim) & marks)
        because = t[0] in CERTAIN_KINDS or through
        weight = top if through else impacts.get(t[0], 0.0)
        out.append(Fact(f"F{i}", t[0], t[1], claim, weight, because, t[0] in against))
    return out


def template_text(found: Sequence[Fact]) -> str:
    """The template arm: every fact, in order, with no LLM."""
    return " ".join(f.text for f in found)
