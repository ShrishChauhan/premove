"""Piece relations from legal moves only: hanging pieces, pins and discovered attacks (G1a).

`board_tags.hanging_pieces` counts every attacker, pinned or not, and ignores the side to
move. The coach needs facts the side to move can act on, so this module uses legal moves.

SEE (static exchange evaluation) plays out the captures on one square. At each step the side
to move recaptures with its cheapest legal capturer or stops, whichever is better for it. A
pinned piece has no legal capture, so it drops out of the exchange.
"""

from dataclasses import dataclass

import chess

VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 1000,
}
"""Piece values in pawns. The king outranks every piece, so a pin to it is always a pin."""
_TARGETS = (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)
_SLIDERS = (chess.BISHOP, chess.ROOK, chess.QUEEN)


@dataclass(frozen=True)
class Hanging:
    """A piece of `color` that the other side wins `gain` pawns by taking."""

    square: chess.Square
    piece: chess.PieceType
    color: chess.Color
    gain: int


@dataclass(frozen=True)
class Pin:
    """`pinner` pins the piece on `pinned` to the piece on `behind`. `color` owns both."""

    pinner: chess.Square
    pinned: chess.Square
    behind: chess.Square
    color: chess.Color


@dataclass(frozen=True)
class Discovered:
    """A move opened the line from the mover's `slider` to the enemy piece on `target`."""

    slider: chess.Square
    target: chess.Square
    color: chess.Color


def _value(board: chess.Board, square: chess.Square) -> int:
    return VALUES[board.piece_type_at(square) or chess.PAWN]


def _gain(board: chess.Board, move: chess.Move) -> int:
    """Material the capture takes, plus the promotion gain."""
    gain = _value(board, move.to_square)
    if move.promotion:
        gain += VALUES[move.promotion] - VALUES[chess.PAWN]
    return gain


def _captures(board: chess.Board, square: chess.Square) -> list[chess.Move]:
    return [m for m in board.legal_moves if m.to_square == square and board.is_capture(m)]


def see(board: chess.Board, square: chess.Square) -> int:
    """What the side to move gains on `square` when both sides take or stop at will.

    Args:
        board: Any position. Not changed.
        square: The square of the exchange.

    Returns:
        The gain in pawns, 0 or more. Each step uses the cheapest legal capturer.
    """
    moves = _captures(board, square)
    if not moves:
        return 0
    move = min(moves, key=lambda m: (_value(board, m.from_square), m.promotion or 0))
    after = board.copy(stack=False)
    after.push(move)
    return max(0, _gain(board, move) - see(after, square))


def win(board: chess.Board, square: chess.Square) -> int:
    """The best gain for the side to move from any first capture on `square`, then SEE."""
    best = 0
    for move in _captures(board, square):
        after = board.copy(stack=False)
        after.push(move)
        best = max(best, _gain(board, move) - see(after, square))
    return best


def hanging(board: chess.Board) -> list[Hanging]:
    """Knights, bishops, rooks and queens of the side not to move that the side to move wins.

    Args:
        board: Any position. Not changed.

    Returns:
        One entry per piece with a gain above 0, sorted by square.
    """
    color = not board.turn
    out = []
    for square in sorted(chess.SquareSet(board.occupied_co[color])):
        piece = board.piece_type_at(square)
        if piece in _TARGETS and (gain := win(board, square)) > 0:
            out.append(Hanging(square, piece or chess.PAWN, color, gain))
    return out


def threatened(board: chess.Board, color: chess.Color) -> list[Hanging]:
    """Pieces of `color` the other side would win if it moved next.

    Returns:
        `hanging` of the position with the other side to move. Empty when `color` is to move and
        in check, because the other side cannot move next.
    """
    if board.turn != color:
        return hanging(board)
    if board.is_check():
        return []
    passed = board.copy(stack=False)
    passed.push(chess.Move.null())
    return hanging(passed)


def pins(board: chess.Board) -> list[Pin]:
    """Every pin on the board, of both sides.

    A pin needs a slider whose line passes through exactly one piece of the other side and
    then reaches a piece of that side worth more: the king, or a more valuable piece.
    The slider must move along that line: bishops on diagonals, rooks on ranks and files.

    Returns:
        Pins sorted by the pinned square.
    """
    out = []
    for color in (chess.WHITE, chess.BLACK):
        own = sorted(chess.SquareSet(board.occupied_co[color]))
        sliders = [
            s
            for s in chess.SquareSet(board.occupied_co[not color])
            if board.piece_type_at(s) in _SLIDERS
        ]
        for pinner in sliders:
            kind = board.piece_type_at(pinner)
            for behind in own:
                line = chess.SquareSet(chess.between(pinner, behind))
                if not line:
                    continue
                straight = chess.square_rank(pinner) == chess.square_rank(behind) or (
                    chess.square_file(pinner) == chess.square_file(behind)
                )
                if (straight and kind == chess.BISHOP) or (not straight and kind == chess.ROOK):
                    continue
                blockers = line & board.occupied
                if len(blockers) != 1:
                    continue
                pinned = next(iter(blockers))
                if board.color_at(pinned) != color or pinned == behind:
                    continue
                if _value(board, behind) > _value(board, pinned):
                    out.append(Pin(pinner, pinned, behind, color))
    return sorted(out, key=lambda p: (p.pinned, p.pinner, p.behind))


def discovered(board: chess.Board, move: chess.Move) -> list[Discovered]:
    """Lines the move opens from the mover's other sliders to enemy pieces.

    A target counts when it is the king (discovered check), worth more than the slider, or
    a piece the mover would win if it moved again.

    Args:
        board: The position before the move. Not changed.
        move: A legal move.

    Returns:
        Sorted by slider, then target.
    """
    mover = board.turn
    after = board.copy(stack=False)
    after.push(move)
    loose = {h.square for h in threatened(after, not mover)}
    out = []
    for slider in chess.SquareSet(after.occupied_co[mover]):
        if slider == move.to_square or after.piece_type_at(slider) not in _SLIDERS:
            continue
        for target in after.attacks(slider) & after.occupied_co[not mover]:
            if move.from_square not in chess.SquareSet(chess.between(slider, target)):
                continue
            worth = _value(after, target) > _value(after, slider)
            if after.piece_type_at(target) == chess.KING or worth or target in loose:
                out.append(Discovered(slider, target, mover))
    return sorted(out, key=lambda d: (d.slider, d.target))
