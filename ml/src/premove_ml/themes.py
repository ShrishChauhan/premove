"""Rule-based theme tagger: the baseline for the theme classifier.

Board convention. A Lichess puzzle FEN is the position before the opponent's last move,
and `Moves[0]` is that move. Every rule runs on the position after `Moves[0]`, with the
solver to move. The line is the rest of `Moves`. So `hangingPiece` means hanging in that
position, not in the raw FEN. The product later passes the engine's best line instead.

The rules follow the theme descriptions on lichess.org/training/themes. They are written
here from those descriptions. No Lichess tagger code was read or copied.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, get_args

import chess

from premove_chess import Color, hanging_pieces

Theme = Literal[
    "mateIn1",
    "mateIn2",
    "backRankMate",
    "doubleCheck",
    "discoveredAttack",
    "fork",
    "pin",
    "skewer",
    "hangingPiece",
    "trappedPiece",
]
THEMES: tuple[Theme, ...] = get_args(Theme)

RULES_VERSION = "v2"
"""Bump on any rule change, so scores from different rules never mix.

v2 takes the hanging list from `premove_chess.hanging_pieces`. Its output equals v1.
"""

PIECE_VALUES: dict[chess.PieceType, float] = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: float("inf"),
}
"""Piece values in pawns, as in chess-core `board-tags.ts`. The king is priceless."""

PIECES_THAT_HANG = (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)
SLIDERS = (chess.BISHOP, chess.ROOK, chess.QUEEN)


@dataclass(frozen=True)
class _Ply:
    """One move of the line, with the boards before and after it."""

    before: chess.Board
    move: chess.Move
    after: chess.Board
    by_solver: bool


def _value(board: chess.Board, square: chess.Square) -> float:
    piece_type = board.piece_type_at(square)
    return 0 if piece_type is None else PIECE_VALUES[piece_type]


def _is_hanging(board: chess.Board, square: chess.Square) -> bool:
    """Attacked, and undefended or attacked by a cheaper piece. Pins are ignored."""
    color = board.color_at(square)
    if color is None:
        return False
    attackers = board.attackers(not color, square)
    if not attackers:
        return False
    defended = bool(board.attackers(color, square))
    return not defended or min(_value(board, s) for s in attackers) < _value(board, square)


def _hanging_pieces(board: chess.Board, color: chess.Color) -> set[chess.Square]:
    """Squares of the knights, bishops, rooks and queens of `color` that the other side can win."""
    side: Color = "white" if color == chess.WHITE else "black"
    return {chess.parse_square(s) for s in hanging_pieces(board.fen(), side)}


def _captured_later(plies: Sequence[_Ply], i: int, square: chess.Square) -> bool:
    """Whether the solver captures the piece on `square` after ply `i`. Follows it if it moves."""
    for ply in plies[i + 1 :]:
        if ply.by_solver and ply.move.to_square == square and ply.before.is_capture(ply.move):
            return True
        if not ply.by_solver and ply.move.from_square == square:
            square = ply.move.to_square
    return False


def _solver_mates_in(plies: Sequence[_Ply]) -> int | None:
    """The number of solver moves when the line ends in the solver's checkmate."""
    if not plies or not plies[-1].by_solver or not plies[-1].after.is_checkmate():
        return None
    return sum(ply.by_solver for ply in plies)


def _is_back_rank_mate(plies: Sequence[_Ply]) -> bool:
    """Mate on the king's first rank by a rook or queen on that rank. Own pieces fill the rank in front."""
    if _solver_mates_in(plies) is None:
        return False
    board = plies[-1].after
    loser = board.turn
    king = board.king(loser)
    assert king is not None
    back = 0 if loser == chess.WHITE else 7
    if chess.square_rank(king) != back:
        return False
    if not any(
        board.piece_type_at(s) in (chess.ROOK, chess.QUEEN) and chess.square_rank(s) == back
        for s in board.checkers()
    ):
        return False
    front = back + (1 if loser == chess.WHITE else -1)
    files = range(max(0, chess.square_file(king) - 1), min(7, chess.square_file(king) + 1) + 1)
    return all(board.color_at(chess.square(f, front)) == loser for f in files)


def _is_double_check(ply: _Ply) -> bool:
    return len(ply.after.checkers()) >= 2


def _is_discovered_attack(plies: Sequence[_Ply], i: int) -> bool:
    """The move uncovers a slider that now checks, or hits a piece the solver later takes."""
    ply = plies[i]
    board, solver = ply.after, ply.before.turn
    for piece_type in SLIDERS:
        for slider in board.pieces(piece_type, solver):
            if slider == ply.move.to_square:
                continue
            for target in board.attacks(slider) & board.occupied_co[not solver]:
                if not chess.BB_SQUARES[ply.move.from_square] & chess.between(slider, target):
                    continue
                if board.piece_type_at(target) == chess.KING or _captured_later(plies, i, target):
                    return True
    return False


def _is_fork(plies: Sequence[_Ply], i: int) -> bool:
    """The moved piece hits two targets. The solver later takes one that is not the king."""
    board, solver, mover = plies[i].after, plies[i].before.turn, plies[i].move.to_square
    targets = [
        t
        for t in board.attacks(mover) & board.occupied_co[not solver]
        if board.piece_type_at(t) == chess.KING
        or _value(board, t) > _value(board, mover)
        or not board.attackers(not solver, t)
    ]
    if len(targets) < 2:
        return False
    return any(
        _captured_later(plies, i, t) for t in targets if board.piece_type_at(t) != chess.KING
    )


def _is_pin(plies: Sequence[_Ply], i: int) -> bool:
    """An enemy piece is pinned to its king. The solver later takes it."""
    board, enemy = plies[i].after, not plies[i].before.turn
    return any(
        board.is_pinned(enemy, square) and _captured_later(plies, i, square)
        for square in chess.SquareSet(board.occupied_co[enemy] & ~board.kings)
    )


def _is_skewer(plies: Sequence[_Ply], i: int) -> bool:
    """A slider hits the king, queen or rook. It moves away. The slider takes a cheaper piece behind."""
    if i + 2 >= len(plies):
        return False
    hit, reply, take = plies[i], plies[i + 1], plies[i + 2]
    slider = hit.move.to_square
    front = reply.move.from_square
    if (
        hit.after.piece_type_at(slider) not in SLIDERS
        or hit.after.piece_type_at(front) not in (chess.KING, chess.QUEEN, chess.ROOK)
        or hit.after.color_at(front) == hit.before.turn
        or not hit.after.attacks(slider) & chess.BB_SQUARES[front]
        or take.move.from_square != slider
        or not take.before.is_capture(take.move)
    ):
        return False
    behind = take.move.to_square
    in_line = chess.between(slider, behind) & chess.BB_SQUARES[front]
    return bool(in_line) and _value(take.before, behind) < _value(hit.after, front)


def _is_hanging_piece(plies: Sequence[_Ply]) -> bool:
    """The first solver move takes a piece that hangs in the starting position."""
    first = plies[0]
    return first.before.is_capture(first.move) and first.move.to_square in _hanging_pieces(
        first.before, not first.before.turn
    )


def _is_trapped(plies: Sequence[_Ply], i: int) -> bool:
    """A quiet move leaves an enemy piece attacked with moves but no safe square. It is taken later.

    The piece hangs after the move but not before, is not pinned and has at least one legal
    move. The move gives no check: a piece lost to a check is not trapped.
    """
    board, enemy = plies[i].after, not plies[i].before.turn
    if board.is_check():
        return False
    hanging_before = _hanging_pieces(plies[i].before, enemy)
    for square in _hanging_pieces(board, enemy) - hanging_before:
        if board.is_pinned(enemy, square):
            continue
        escapes = [m for m in board.legal_moves if m.from_square == square]
        if (
            escapes
            and all(_lands_hanging(board, m) for m in escapes)
            and _captured_later(plies, i, square)
        ):
            return True
    return False


def _lands_hanging(board: chess.Board, move: chess.Move) -> bool:
    board = board.copy(stack=False)
    board.push(move)
    return _is_hanging(board, move.to_square)


def _replay(board: chess.Board, line: Sequence[str], first_ply: int) -> list[_Ply]:
    board = board.copy(stack=False)
    solver = board.turn
    plies = []
    for n, uci in enumerate(line, first_ply):
        try:
            move = chess.Move.from_uci(uci)
        except ValueError:
            move = chess.Move.null()
        if not move or not board.is_legal(move):
            raise ValueError(f"illegal move at ply {n}")
        before = board.copy(stack=False)
        board.push(move)
        plies.append(_Ply(before, move, board.copy(stack=False), before.turn == solver))
    return plies


def _tag(plies: Sequence[_Ply]) -> frozenset[Theme]:
    found: set[Theme] = set()
    if not plies:
        return frozenset()
    mates_in = _solver_mates_in(plies)
    if mates_in == 1:
        found.add("mateIn1")
    elif mates_in == 2:
        found.add("mateIn2")
    if _is_back_rank_mate(plies):
        found.add("backRankMate")
    if _is_hanging_piece(plies):
        found.add("hangingPiece")
    for i, ply in enumerate(plies):
        if not ply.by_solver:
            continue
        if _is_double_check(ply):
            found.add("doubleCheck")
        if _is_discovered_attack(plies, i):
            found.add("discoveredAttack")
        if _is_fork(plies, i):
            found.add("fork")
        if _is_pin(plies, i):
            found.add("pin")
        if _is_skewer(plies, i):
            found.add("skewer")
        if _is_trapped(plies, i):
            found.add("trappedPiece")
    return frozenset(found)


def tag_line(board: chess.Board, line: Sequence[str]) -> frozenset[Theme]:
    """Tag a line played from a position.

    Args:
        board: The position with the solver to move. It is not changed.
        line: UCI moves, solver first.

    Returns:
        The themes the rules find. Empty for an empty or quiet line.

    Raises:
        ValueError: A move is not legal. The message names the ply, never the position.
    """
    return _tag(_replay(board, line, 1))


def puzzle_start(fen: str, moves: str | Sequence[str]) -> tuple[chess.Board, list[str]]:
    """The position a Lichess puzzle is solved from, and the solver's line.

    Args:
        fen: The Lichess puzzle FEN, before the opponent's last move.
        moves: The Lichess `Moves` field, as one space-separated string or a list.

    Returns:
        The board after `Moves[0]`, with the solver to move, and the rest of `Moves`.

    Raises:
        ValueError: The FEN is invalid or `Moves[0]` is not legal. The message holds no position.
    """
    moves = moves.split() if isinstance(moves, str) else list(moves)
    try:
        board = chess.Board(fen)
    except ValueError:
        raise ValueError("invalid FEN") from None
    setup = _replay(board, moves[:1], 1)
    return (setup[-1].after if setup else board), moves[1:]


def tag_puzzle(fen: str, moves: str | Sequence[str]) -> frozenset[Theme]:
    """Tag a Lichess puzzle. Plays `Moves[0]` first, then tags the rest from there.

    Args:
        fen: The Lichess puzzle FEN, before the opponent's last move.
        moves: The Lichess `Moves` field, as one space-separated string or a list.

    Returns:
        The themes the rules find.

    Raises:
        ValueError: The FEN is invalid or a move is not legal. The message holds no position.
    """
    start, line = puzzle_start(fen, moves)
    return _tag(_replay(start, line, 2))
