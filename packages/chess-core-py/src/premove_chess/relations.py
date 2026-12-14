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
        `hanging` of the position with the other side to move. When `color` is to move and in
        check, it must answer the check first. A piece then counts when the other side still
        wins it after every legal reply, with the smallest gain. Empty after checkmate.
    """
    if board.turn != color:
        return hanging(board)
    if not board.is_check():
        passed = board.copy(stack=False)
        passed.push(chess.Move.null())
        return hanging(passed)
    common: dict[chess.Square, Hanging] | None = None
    for reply in board.legal_moves:
        after = board.copy(stack=False)
        after.push(reply)
        found = {h.square: h for h in hanging(after)}
        if common is None:
            common = found
        common = {
            s: min(h, found[s], key=lambda x: x.gain) for s, h in common.items() if s in found
        }
        if not common:
            return []
    return sorted((common or {}).values(), key=lambda h: h.square)


def _taken(board: chess.Board, square: chess.Square, by: chess.Square | None = None) -> bool:
    """The side to move can take the enemy piece on `square` and lose no material after SEE.

    `by` limits the captures to the piece on that square.
    """
    if board.color_at(square) != (not board.turn):
        return False
    for move in _captures(board, square):
        if by is not None and move.from_square != by:
            continue
        after = board.copy(stack=False)
        after.push(move)
        if _gain(board, move) - see(after, square) >= 0:
            return True
    return False


def _holds(board: chess.Board, pin: Pin) -> bool:
    """The pin holds something (G6d).

    It holds when the behind piece is the king, when the escape loses material, or when the
    pinned piece is attacked more times than it is defended. The escape test takes the pinned
    piece off, gives the pinner's side the move and lets the pinner take the piece behind. It
    counts when that capture gains after SEE.
    """
    if board.piece_type_at(pin.behind) == chess.KING:
        return True
    escaped = board.copy(stack=False)
    escaped.remove_piece_at(pin.pinned)
    escaped.turn = not pin.color
    escaped.ep_square = None
    take = chess.Move(pin.pinner, pin.behind)
    if escaped.is_legal(take):
        after = escaped.copy(stack=False)
        after.push(take)
        if _value(board, pin.behind) - see(after, pin.behind) > 0:
            return True
    attackers = board.attackers(not pin.color, pin.pinned)
    return len(attackers) > len(board.attackers(pin.color, pin.pinned))


def pins(board: chess.Board) -> list[Pin]:
    """Every pin on the board, of both sides.

    A pin needs a slider whose line passes through exactly one piece of the other side and
    then reaches a piece of that side worth more: the king, or a more valuable piece.
    The slider must move along that line: bishops on diagonals, rooks on ranks and files.
    A pawn counts as pinned only to its king. A pawn pinned to a piece wins nothing (G6c).
    A pin must also hold something, as `_holds` says (G6d). A pin is dropped when the pinned
    side is to move and the pinned piece takes the pinner for free or for an even trade (G6e).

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
                if board.piece_type_at(pinned) == chess.PAWN and (
                    board.piece_type_at(behind) != chess.KING
                ):
                    continue
                pin = Pin(pinner, pinned, behind, color)
                if _value(board, behind) <= _value(board, pinned) or not _holds(board, pin):
                    continue
                if not (board.turn == color and _taken(board, pinner, by=pinned)):
                    out.append(pin)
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


# G2a1: the rest of the relation map.


@dataclass(frozen=True)
class Fork:
    """The piece on `square` of `color` attacks two or more worthwhile `targets`."""

    square: chess.Square
    targets: tuple[chess.Square, ...]
    color: chess.Color


@dataclass(frozen=True)
class Skewer:
    """`slider` attacks `front`, and `behind` stands next on the line. `color` owns both."""

    slider: chess.Square
    front: chess.Square
    behind: chess.Square
    color: chess.Color


@dataclass(frozen=True)
class Battery:
    """Two sliders of `color` on one line with nothing between them. `first` < `second`."""

    first: chess.Square
    second: chess.Square
    color: chess.Color


@dataclass(frozen=True)
class SoleDefender:
    """The piece on `defender` is the only legal defender of the attacked `target`."""

    defender: chess.Square
    target: chess.Square
    color: chess.Color


@dataclass(frozen=True)
class Overloaded:
    """The piece on `square` is the sole defender of every square in `targets`."""

    square: chess.Square
    targets: tuple[chess.Square, ...]
    color: chess.Color


@dataclass(frozen=True)
class Block:
    """The moved piece on `square` closes the line from the enemy `slider` to `target`."""

    square: chess.Square
    slider: chess.Square
    target: chess.Square
    color: chess.Color


def _rides(kind: chess.PieceType | None, a: chess.Square, b: chess.Square) -> bool:
    """A piece of this kind moves along the line from `a` to `b`."""
    straight = chess.square_rank(a) == chess.square_rank(b) or (
        chess.square_file(a) == chess.square_file(b)
    )
    if kind == chess.QUEEN:
        return True
    return kind == (chess.ROOK if straight else chess.BISHOP)


def forks(board: chess.Board) -> list[Fork]:
    """Pieces that attack two or more enemy pieces that are the king, worth more, or loose.

    A fork is dropped when the forked side is to move and takes the forker for free or for an
    even trade (G6c).

    Returns:
        Sorted by square. Targets are sorted.
    """
    out = []
    for color in (chess.WHITE, chess.BLACK):
        loose = {h.square for h in threatened(board, not color)}
        for square in sorted(chess.SquareSet(board.occupied_co[color])):
            worth = _value(board, square)
            targets = tuple(
                sorted(
                    t
                    for t in board.attacks(square) & board.occupied_co[not color]
                    if board.piece_type_at(t) == chess.KING
                    or _value(board, t) > worth
                    or t in loose
                )
            )
            if len(targets) >= 2 and not (board.turn != color and _taken(board, square)):
                out.append(Fork(square, targets, color))
    return sorted(out, key=lambda f: f.square)


def skewers(board: chess.Board) -> list[Skewer]:
    """Lines from a slider through an enemy piece to a cheaper or equal enemy piece behind it.

    The front piece must be the king or worth more than the slider. The piece behind must be a
    knight, bishop, rook or queen that the slider wins once the front piece moves: no other
    defender, or worth more than the slider. No skewer counts on a mating board, or when the
    skewered side is to move and takes the slider for free or for an even trade (G6c).

    Returns:
        Sorted by slider, then front.
    """
    if board.is_checkmate():
        return []
    out = []
    for color in (chess.WHITE, chess.BLACK):
        own = sorted(chess.SquareSet(board.occupied_co[color]))
        for slider in chess.SquareSet(board.occupied_co[not color]):
            kind = board.piece_type_at(slider)
            if kind not in _SLIDERS or (board.turn == color and _taken(board, slider)):
                continue
            for front in own:
                if front not in board.attacks(slider):
                    continue
                if _value(board, front) <= _value(board, slider):
                    continue
                for behind in own:
                    line = chess.SquareSet(chess.between(slider, behind))
                    if front not in line or not _rides(kind, slider, behind):
                        continue
                    if board.piece_type_at(behind) not in _TARGETS:
                        continue
                    guards = board.attackers(color, behind) - chess.SquareSet([front])
                    if guards and _value(board, behind) <= _value(board, slider):
                        continue
                    if len(line & board.occupied) == 1 and (
                        _value(board, behind) <= _value(board, front)
                    ):
                        out.append(Skewer(slider, front, behind, color))
    return sorted(out, key=lambda s: (s.slider, s.front))


def batteries(board: chess.Board) -> list[Battery]:
    """Pairs of sliders of one side on one line, nothing between, both riding that line."""
    out = []
    for color in (chess.WHITE, chess.BLACK):
        sliders = sorted(
            s
            for s in chess.SquareSet(board.occupied_co[color])
            if board.piece_type_at(s) in _SLIDERS
        )
        for i, a in enumerate(sliders):
            for b in sliders[i + 1 :]:
                if b not in board.attacks(a):
                    continue
                if _rides(board.piece_type_at(a), a, b) and _rides(board.piece_type_at(b), b, a):
                    out.append(Battery(a, b, color))
    return sorted(out, key=lambda x: (x.first, x.second))


def _legal_defenders(board: chess.Board, target: chess.Square) -> list[chess.Square]:
    """Pieces of the target's side that attack it and are not pinned off the line to it."""
    color = board.color_at(target)
    if color is None:
        return []
    out = []
    for d in board.attackers(color, target):
        if board.is_pinned(color, d) and target not in board.pin(color, d):
            continue
        out.append(d)
    return sorted(out)


def sole_defenders(board: chess.Board) -> list[SoleDefender]:
    """Attacked knights, bishops, rooks and queens with exactly one legal defender."""
    out = []
    for color in (chess.WHITE, chess.BLACK):
        for target in sorted(chess.SquareSet(board.occupied_co[color])):
            if board.piece_type_at(target) not in _TARGETS:
                continue
            if not board.attackers(not color, target):
                continue
            defenders = _legal_defenders(board, target)
            if len(defenders) == 1:
                out.append(SoleDefender(defenders[0], target, color))
    return sorted(out, key=lambda d: (d.defender, d.target))


def overloaded(board: chess.Board) -> list[Overloaded]:
    """Pieces that are the sole defender of two or more attacked pieces."""
    by: dict[chess.Square, list[chess.Square]] = {}
    for d in sole_defenders(board):
        by.setdefault(d.defender, []).append(d.target)
    return [
        Overloaded(square, tuple(sorted(targets)), bool(board.color_at(square)))
        for square, targets in sorted(by.items())
        if len(targets) >= 2
    ]


def blocks(board: chess.Board, move: chess.Move) -> list[Block]:
    """Lines from enemy sliders to the mover's pieces that the moved piece now closes."""
    mover = board.turn
    out = []
    for slider in chess.SquareSet(board.occupied_co[not mover]):
        if board.piece_type_at(slider) not in _SLIDERS or slider == move.to_square:
            continue
        for target in board.attacks(slider) & board.occupied_co[mover]:
            if target == move.from_square:
                continue
            if move.to_square in chess.SquareSet(chess.between(slider, target)):
                out.append(Block(move.to_square, slider, target, mover))
    return sorted(out, key=lambda b: (b.slider, b.target))
