"""Positional concepts present on the board: pawn weaknesses, files, holes, outposts, rooks (G5a).

G5e tightens holes, outposts, files and structures after the G5d hand labels, and adds open
diagonals. See `ml/model-cards/concepts.md`.

Board only, no engine. Each detector covers both sides and returns sorted plain data.
A "relative rank" counts from the side's own back rank: 0 is White's 1st or Black's 8th.

Definitions follow the Chessprogramming wiki (https://www.chessprogramming.org/):
- Isolated Pawn: no own pawn on an adjacent file.
- Doubled Pawn: two or more own pawns on one file. Every pawn on such a file counts here.
- Passed Pawn: no enemy pawn ahead on the same or an adjacent file. Own pawns ahead do not count.
- Backward Pawn and Backward Pawns (Bitboards): no own pawn on an adjacent file level or behind,
  so no own pawn can defend the stop square, and an enemy pawn (a sentry) attacks the stop square.
  Isolated pawns are left out, so each weak pawn gets one name.
- Open File and Half-open File: no pawns, or no own pawn but an enemy pawn.
- Usable files (G5e): an open or half-open file of a side counts only when a rook or queen of
  that side stands on it or reaches it in one move (G5f: file reach 1 or less). `open_files` and `half_open_files` stay
  board-only facts.
- Holes: a square no own pawn can ever attack, on the own 3rd and 4th rank in the extended
  centre (files c to f). Blocked pawns still count as able to advance. G5e: the square is empty
  or holds an enemy piece, the enemy has a knight or a bishop of the square's colour, the side
  kept a pawn on an adjacent file, and the board is no pawn-sparse endgame.
- Outposts: a square on the side's 4th to 6th rank, defended by an own pawn, that
  no enemy pawn can ever attack. Squares with a pawn on them do not count. G5e: the side has a
  knight or a bishop of the square's colour. Squares on the a and h files are `rim` and sort last.
- Reach (G5f): the fewest moves a piece needs to a square or file on the current board, up
  to 3. After Botvinnik's Pioneer and Stilman's trajectories. The piece leaves its square,
  own pieces block, and squares on the route are empty and safe from enemy pawns. Reach
  ignores the opponent's replies: "can reach d5 in two moves", never "should go to d5".
- Safe reach (G5i, offline until its TypeScript port): reach where the piece must not lose
  material on any stop or on the last square, by static exchange evaluation (`see`).
- Knight route (G5f): a knight move that lowers its reach to an own outpost from 2 to 1.
- King reach (G5k, Python only until a gate passes): the fewest king moves to a square, up to
  4, through empty squares no enemy piece attacks. The last square may hold a loose enemy pawn.
- King route (G5k): with queens off, a king step that lowers king reach to an entry square by
  one. An entry square lies in the enemy half on or next to an enemy pawn, or on an enemy hole.
- Lever (G5f, Kmoch): a pawn push, one or two squares, after which the pawn attacks an enemy
  pawn. Captures do not count.
- Open diagonal (G5e): a bishop or queen on a diagonal of 4 or more squares with no own pawn.
- Bishop Pair: bishops on both square colours.
- Rook on Seventh: the enemy king on the 8th rank or an enemy pawn on the 7th.
- Rook on Open File: a rook on a file with no own pawn. Open or half-open.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass

import chess


@dataclass(frozen=True)
class Pawn:
    """A pawn of `color` on `square` that shows the concept."""

    square: chess.Square
    color: chess.Color


@dataclass(frozen=True)
class SideFile:
    """A file of `color`, 0 for a."""

    file: int
    color: chess.Color


HalfOpenFile = SideFile
"""A file with no pawn of `color` and at least one enemy pawn."""


@dataclass(frozen=True)
class Hole:
    """A square no pawn of `color` can ever attack, on its 3rd or 4th rank, files c to f."""

    square: chess.Square
    color: chess.Color


@dataclass(frozen=True)
class Outpost:
    """An outpost of `color`. `piece` is its knight or bishop on the square, else None."""

    square: chess.Square
    color: chess.Color
    piece: chess.PieceType | None
    rim: bool = False


@dataclass(frozen=True)
class Route:
    """A knight of `color` on `square` that steps `to` a square one move from outpost `target`."""

    square: chess.Square
    to: chess.Square
    target: chess.Square
    color: chess.Color


@dataclass(frozen=True)
class KingRoute:
    """The king of `color` on `square` steps `to` a square one move nearer entry square `target`."""

    square: chess.Square
    to: chess.Square
    target: chess.Square
    color: chess.Color


@dataclass(frozen=True)
class Lever:
    """A pawn of `color` on `square` that pushes `to` a square where it attacks an enemy pawn."""

    square: chess.Square
    to: chess.Square
    color: chess.Color


@dataclass(frozen=True)
class Rook:
    """A rook of `color` on `square` that shows the concept."""

    square: chess.Square
    color: chess.Color


@dataclass(frozen=True)
class RookFile:
    """A rook on a file with no own pawn. `open` is False when an enemy pawn stands on it."""

    square: chess.Square
    color: chess.Color
    open: bool


@dataclass(frozen=True)
class Diagonal:
    """A bishop or queen of `color` on `square` with an open diagonal.

    `rising` is True for the a1 to h8 direction, False for a8 to h1.
    """

    square: chess.Square
    color: chess.Color
    rising: bool


_COLORS = (chess.WHITE, chess.BLACK)
SPARSE_PAWNS = 6
"""A board with this many pawns or fewer, both sides together, is a pawn-sparse endgame."""
FEW_PIECES = 2
"""With queens off, a side with this many pieces or fewer, kings and pawns aside, has few."""


def few_pieces(board: chess.Board, limit: int = FEW_PIECES, either: bool = False) -> bool:
    """No queens, and each side (or with `either`, one side) has `limit` or fewer pieces.

    Pieces are knights, bishops and rooks. Each concept picks its own `limit`.
    """
    if board.queens:
        return False
    minor_major = board.knights | board.bishops | board.rooks
    counts = [chess.popcount(minor_major & board.occupied_co[c]) <= limit for c in _COLORS]
    return any(counts) if either else all(counts)


def sparse_endgame(board: chess.Board) -> bool:
    """`SPARSE_PAWNS` or fewer pawns in all, or few pieces. Holes mean little here."""
    return chess.popcount(board.pawns) <= SPARSE_PAWNS or few_pieces(board)


def _uses_square(board: chess.Board, color: chess.Color, square: chess.Square) -> bool:
    """`color` has a knight, or a bishop on the colour of `square`."""
    light = chess.BB_SQUARES[square] & chess.BB_LIGHT_SQUARES
    shade = chess.BB_LIGHT_SQUARES if light else chess.BB_DARK_SQUARES
    return bool(
        board.pieces_mask(chess.KNIGHT, color) or board.pieces_mask(chess.BISHOP, color) & shade
    )


def _rank(square: chess.Square, color: chess.Color) -> int:
    """The relative rank of the square for `color`."""
    rank = chess.square_rank(square)
    return rank if color == chess.WHITE else 7 - rank


def _pawn_ranks(
    board: chess.Board, color: chess.Color, side: chess.Color, files: list[int]
) -> list[int]:
    """Relative ranks for `color` of the pawns of `side` on `files`."""
    return [
        _rank(s, color) for s in board.pieces(chess.PAWN, side) if chess.square_file(s) in files
    ]


def _adjacent(file: int) -> list[int]:
    return [f for f in (file - 1, file + 1) if 0 <= f <= 7]


def _pawns(
    board: chess.Board, shows: Callable[[chess.Board, chess.Square, chess.Color], bool]
) -> list[Pawn]:
    """Every pawn of both sides for which `shows(board, square, color)` holds, by square."""
    return sorted(
        (
            Pawn(s, color)
            for color in _COLORS
            for s in board.pieces(chess.PAWN, color)
            if shows(board, s, color)
        ),
        key=lambda p: p.square,
    )


def _isolated(board: chess.Board, square: chess.Square, color: chess.Color) -> bool:
    return not _pawn_ranks(board, color, color, _adjacent(chess.square_file(square)))


def isolated_pawns(board: chess.Board) -> list[Pawn]:
    """Pawns with no own pawn on an adjacent file."""
    return _pawns(board, _isolated)


def doubled_pawns(board: chess.Board) -> list[Pawn]:
    """Pawns that share their file with another own pawn."""
    return _pawns(board, lambda b, s, c: len(_pawn_ranks(b, c, c, [chess.square_file(s)])) > 1)


def passed_pawns(board: chess.Board) -> list[Pawn]:
    """Pawns with no enemy pawn ahead on the same or an adjacent file."""

    def passed(b: chess.Board, s: chess.Square, c: chess.Color) -> bool:
        file = chess.square_file(s)
        ahead = _pawn_ranks(b, c, not c, [file, *_adjacent(file)])
        return all(r <= _rank(s, c) for r in ahead)

    return _pawns(board, passed)


def backward_pawns(board: chess.Board) -> list[Pawn]:
    """Pawns that no own pawn can ever defend and whose stop square an enemy pawn attacks.

    Isolated pawns are left out. They show as `isolated_pawns`.
    """

    def backward(b: chess.Board, s: chess.Square, c: chess.Color) -> bool:
        beside = _pawn_ranks(b, c, c, _adjacent(chess.square_file(s)))
        if not beside or any(r <= _rank(s, c) for r in beside):
            return False
        stop = s + (8 if c == chess.WHITE else -8)
        return bool(b.attackers(not c, stop) & b.pieces(chess.PAWN, not c))

    return _pawns(board, backward)


def open_files(board: chess.Board) -> list[int]:
    """Files with no pawns, 0 for a."""
    pawns = board.pawns
    return [f for f in range(8) if not pawns & chess.BB_FILES[f]]


def half_open_files(board: chess.Board) -> list[HalfOpenFile]:
    """Files with no own pawn and an enemy pawn, sorted by file, White first."""
    return [
        HalfOpenFile(f, color)
        for f in range(8)
        for color in _COLORS
        if not _pawn_ranks(board, color, color, [f]) and _pawn_ranks(board, color, not color, [f])
    ]


def _never_attacked(board: chess.Board, square: chess.Square, by: chess.Color) -> bool:
    """No pawn of `by` stands on an adjacent file where it could advance to attack `square`."""
    behind = _pawn_ranks(board, by, by, _adjacent(chess.square_file(square)))
    return all(r >= _rank(square, by) for r in behind)


REACH_CAP = 3
"""Reach counts moves up to this cap. Past it a square counts as out of reach."""


def _moves(piece: chess.PieceType, square: chess.Square, occupied: int) -> int:
    """Squares a `piece` on `square` attacks, as a mask. Sliders stop at the first piece."""
    if piece == chess.KNIGHT:
        return chess.BB_KNIGHT_ATTACKS[square]
    diagonal = chess.BB_DIAG_ATTACKS[square][chess.BB_DIAG_MASKS[square] & occupied]
    straight = (
        chess.BB_RANK_ATTACKS[square][chess.BB_RANK_MASKS[square] & occupied]
        | chess.BB_FILE_ATTACKS[square][chess.BB_FILE_MASKS[square] & occupied]
    )
    return {chess.BISHOP: diagonal, chess.ROOK: straight}.get(piece, diagonal | straight)


SEE_VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 0,
}
"""Piece values for `see`. The king captures last and is never captured, so its value is unused."""


def see(board: chess.Board, square: chess.Square, color: chess.Color) -> int:
    """Material `color` wins by starting the captures on `square` (static exchange evaluation).

    Swap algorithm: each side takes with its cheapest attacker, and a slider behind a capturer
    joins in (x-ray). Each side may stop when going on would lose. The king takes last and
    never onto a square the other side still attacks. Pins, checks and promotions are ignored.
    0 when the square holds no piece of the other side or `color` has no capture that pays.
    """
    target = board.piece_at(square)
    if target is None or target.color == color:
        return 0
    occupied, side = board.occupied, color
    on_square, won = SEE_VALUES[target.piece_type], []
    while True:
        attackers = board.attackers_mask(side, square, occupied) & occupied
        kind = next((t for t in chess.PIECE_TYPES if attackers & board.pieces_mask(t, side)), None)
        if kind is None:
            break
        mover = chess.lsb(attackers & board.pieces_mask(kind, side))
        occupied &= ~chess.BB_SQUARES[mover]
        if kind == chess.KING and board.attackers_mask(not side, square, occupied) & occupied:
            break
        won.append(on_square)
        on_square, side = SEE_VALUES[kind], not side
    gain = 0
    for value in reversed(won):
        gain = max(0, value - gain)
    return gain


def _arrives_safely(board: chess.Board, start: chess.Square, to: chess.Square) -> bool:
    """The piece on `start` can stand on `to` without losing material, the enemy to move.

    A capture on `to` must at least pay for the piece it takes. An empty square must give the
    enemy no winning capture. The king needs a square the enemy does not attack.
    """
    piece = board.piece_at(start)
    if piece is None:
        return False
    after = board.copy(stack=False)
    victim = after.remove_piece_at(to)
    after.remove_piece_at(start)
    after.set_piece_at(to, piece)
    if piece.piece_type == chess.KING:
        return not after.attackers_mask(not piece.color, to)
    taken = SEE_VALUES[victim.piece_type] if victim else 0
    return see(after, to, not piece.color) <= taken


def _piece_reach(
    board: chess.Board,
    start: chess.Square,
    piece: chess.PieceType,
    color: chess.Color,
    targets: int,
    safe: bool = False,
) -> int | None:
    """Fewest moves for a `piece` of `color` on `start` to a square in `targets`, up to the cap.

    The piece leaves `start`. No move lands on an own piece. A square in the middle of the
    route is empty and not attacked by an enemy pawn. The last square may hold an enemy piece.
    With `safe` (G5i), the piece stands on `start`, and every stop and the last square must
    pass `_arrives_safely` in place of the pawn test.
    """
    here = chess.BB_SQUARES[start]
    if here & targets:
        return 0
    occupied = board.occupied & ~here
    own = board.occupied_co[color] & ~here
    unsafe = 0
    for s in board.pieces(chess.PAWN, not color) if not safe else []:
        unsafe |= chess.BB_PAWN_ATTACKS[not color][s]
    seen, frontier = here, [start]
    for moves in range(1, REACH_CAP + 1):
        stops = []
        for s in frontier:
            for t in chess.scan_forward(_moves(piece, s, occupied) & ~own & ~seen):
                seen |= chess.BB_SQUARES[t]
                target = chess.BB_SQUARES[t] & targets
                if not target and chess.BB_SQUARES[t] & (occupied | unsafe):
                    continue
                if safe and not _arrives_safely(board, start, t):
                    continue
                if target:
                    return moves
                stops.append(t)
        frontier = stops
    return None


def _fewest(values: Iterable[int | None]) -> int | None:
    known = [v for v in values if v is not None]
    return min(known) if known else None


def square_reach(
    board: chess.Board, color: chess.Color, square: chess.Square, safe: bool = False
) -> int | None:
    """Fewest moves for a knight or a same-coloured bishop of `color` to `square`, up to 3.

    0 when one stands there. None when none gets there within the cap. `safe`: safe reach.
    """
    shade = chess.BB_LIGHT_SQUARES if chess.BB_SQUARES[square] & chess.BB_LIGHT_SQUARES else 0
    shade = shade or chess.BB_DARK_SQUARES
    target = chess.BB_SQUARES[square]
    knights = board.pieces(chess.KNIGHT, color)
    bishops = board.pieces_mask(chess.BISHOP, color) & shade
    return _fewest(
        [_piece_reach(board, s, chess.KNIGHT, color, target, safe) for s in knights]
        + [
            _piece_reach(board, s, chess.BISHOP, color, target, safe)
            for s in chess.scan_forward(bishops)
        ]
    )


def file_reach(board: chess.Board, color: chess.Color, file: int, safe: bool = False) -> int | None:
    """Fewest moves for a rook or queen of `color` to any square of `file`, up to 3."""
    return _fewest(
        _piece_reach(
            board, s, board.piece_type_at(s) or chess.ROOK, color, chess.BB_FILES[file], safe
        )
        for s in board.pieces(chess.ROOK, color) | board.pieces(chess.QUEEN, color)
    )


def _usable(board: chess.Board, color: chess.Color, file: int, safe: bool = False) -> bool:
    """A rook or queen of `color` stands on the file or reaches it in one move."""
    reach = file_reach(board, color, file, safe)
    return reach is not None and reach <= 1


def usable_open_files(board: chess.Board, safe: bool = False) -> list[SideFile]:
    """Open files a side's rook or queen stands on or reaches in one move. By file, White first."""
    return [
        SideFile(f, c) for f in open_files(board) for c in _COLORS if _usable(board, c, f, safe)
    ]


def usable_half_open_files(board: chess.Board, safe: bool = False) -> list[HalfOpenFile]:
    """Half-open files a side's rook or queen stands on or reaches in one move."""
    return [h for h in half_open_files(board) if _usable(board, h.color, h.file, safe)]


def holes(board: chess.Board) -> list[Hole]:
    """Squares on a side's 3rd and 4th rank, files c to f, that its pawns can never attack.

    The square is empty or holds an enemy piece, the enemy can use it with a knight or bishop,
    and an own pawn stands on an adjacent file. Pawn-sparse endgames have none.
    """
    if sparse_endgame(board):
        return []
    out = [
        Hole(s, color)
        for color in _COLORS
        for s in chess.SQUARES
        if 2 <= chess.square_file(s) <= 5
        and _rank(s, color) in (2, 3)
        and board.color_at(s) != color
        and _uses_square(board, not color, s)
        and _pawn_ranks(board, color, color, _adjacent(chess.square_file(s)))
        and _never_attacked(board, s, color)
    ]
    return sorted(out, key=lambda h: h.square)


def outposts(board: chess.Board) -> list[Outpost]:
    """Squares on a side's 4th to 6th rank, defended by its pawn, that no enemy pawn can attack.

    The side needs a knight or a bishop of the square's colour. Rim squares sort last.
    """
    out = []
    for color in _COLORS:
        for s in chess.SQUARES:
            if _rank(s, color) not in (3, 4, 5) or board.piece_type_at(s) == chess.PAWN:
                continue
            if not _uses_square(board, color, s):
                continue
            if not board.attackers(color, s) & board.pieces(chess.PAWN, color):
                continue
            if not _never_attacked(board, s, not color):
                continue
            kind = board.piece_type_at(s)
            mine = board.color_at(s) == color and kind in (chess.KNIGHT, chess.BISHOP)
            rim = chess.square_file(s) in (0, 7)
            out.append(Outpost(s, color, kind if mine else None, rim))
    return sorted(out, key=lambda o: (o.rim, o.square))


def knight_routes(board: chess.Board, safe: bool = False) -> list[Route]:
    """Knight moves that lower the knight's reach to an own outpost from 2 to 1.

    The move goes to an empty square no enemy pawn attacks. Rim outposts and outposts an own
    piece holds do not count. One knight move lowers reach by one at most. By square, then step.
    `safe` uses safe reach, and the knight must also stand safely on the step square.
    """
    out = []
    for o in outposts(board):
        if o.rim or board.color_at(o.square) == o.color:
            continue
        target = chess.BB_SQUARES[o.square]
        for s in board.pieces(chess.KNIGHT, o.color):
            if _piece_reach(board, s, chess.KNIGHT, o.color, target, safe) != 2:
                continue
            for t in chess.scan_forward(chess.BB_KNIGHT_ATTACKS[s] & ~board.occupied):
                if not _safe(board, t, o.color) or safe and not _arrives_safely(board, s, t):
                    continue
                step = board
                if safe:  # The knight stands on the step square for the next search.
                    step = board.copy(stack=False)
                    step.set_piece_at(t, step.remove_piece_at(s))
                if _piece_reach(step, t, chess.KNIGHT, o.color, target, safe) == 1:
                    out.append(Route(s, t, o.square, o.color))
    return sorted(out, key=lambda r: (r.square, r.to, r.target))


KING_REACH_CAP = 4
"""King reach counts moves up to this cap."""


def king_reach(board: chess.Board, color: chess.Color, square: chess.Square) -> int | None:
    """Fewest king moves for `color` to `square`, up to 4. None past the cap or with no king.

    A stop is empty and no enemy piece attacks it once the king has left its square. The last
    square is empty or holds an enemy pawn, and the king stands there safely (`_arrives_safely`).
    """
    start = board.king(color)
    if start is None:
        return None
    if start == square:
        return 0
    target = board.piece_at(square)
    if target and (target.color == color or target.piece_type != chess.PAWN):
        return None
    if not _arrives_safely(board, start, square):
        return None
    occupied = board.occupied & ~chess.BB_SQUARES[start]
    unsafe = 0
    for s in chess.SQUARES:
        if board.attackers_mask(not color, s, occupied):
            unsafe |= chess.BB_SQUARES[s]
    seen, frontier = chess.BB_SQUARES[start], [start]
    for moves in range(1, KING_REACH_CAP + 1):
        stops = []
        for s in frontier:
            near = chess.BB_KING_ATTACKS[s]
            if near & chess.BB_SQUARES[square]:
                return moves
            for t in chess.scan_forward(near & ~seen & ~occupied & ~unsafe):
                seen |= chess.BB_SQUARES[t]
                stops.append(t)
        frontier = stops
    return None


def _enemy_hole(board: chess.Board, color: chess.Color, square: chess.Square) -> bool:
    """`square` is a hole of the enemy of `color` by pawns alone, files c to f.

    The enemy's 3rd or 4th rank, a pawn of the enemy on an adjacent file, and none that can
    ever attack the square. Unlike `holes`, no piece or sparse-endgame rule.
    """
    enemy, file = not color, chess.square_file(square)
    return (
        2 <= file <= 5
        and _rank(square, enemy) in (2, 3)
        and bool(_pawn_ranks(board, enemy, enemy, _adjacent(file)))
        and _never_attacked(board, square, enemy)
    )


def entry_squares(board: chess.Board, color: chess.Color) -> list[chess.Square]:
    """Squares in the enemy half the king of `color` reaches in 4 moves or fewer, by square.

    The square is empty or holds an enemy pawn. It is on an enemy pawn or a king step from
    one, or it is an enemy hole.
    """
    pawns = board.pieces_mask(chess.PAWN, not color)
    out = []
    for s in chess.SQUARES:
        if _rank(s, color) < 4 or board.color_at(s) == color:
            continue
        touches = (chess.BB_SQUARES[s] | chess.BB_KING_ATTACKS[s]) & pawns
        if (touches or _enemy_hole(board, color, s)) and king_reach(board, color, s) is not None:
            out.append(s)
    return out


def king_routes(board: chess.Board) -> list[KingRoute]:
    """King steps that lower king reach to an entry square by one. None with a queen on.

    The step goes to an empty square or a loose enemy pawn, where the king stands safely. One
    route per step: the entry square nearest after it, then the lowest. By square, then step.
    """
    if board.queens:
        return []
    out = []
    for color in _COLORS:
        start = board.king(color)
        if start is None:
            continue
        reach = {e: king_reach(board, color, e) for e in entry_squares(board, color)}
        for t in chess.scan_forward(chess.BB_KING_ATTACKS[start] & ~board.occupied_co[color]):
            piece = board.piece_type_at(t)
            if piece not in (None, chess.PAWN) or not _arrives_safely(board, start, t):
                continue
            step = board.copy(stack=False)
            step.remove_piece_at(t)
            step.set_piece_at(t, step.remove_piece_at(start))
            nearer = []
            for e, r in reach.items():
                after = king_reach(step, color, e)
                if r and after is not None and after == r - 1:
                    nearer.append((after, e))
            if nearer:
                out.append(KingRoute(start, t, min(nearer)[1], color))
    return sorted(out, key=lambda r: (r.square, r.to))


def _safe(board: chess.Board, square: chess.Square, color: chess.Color) -> bool:
    """No enemy pawn attacks `square`."""
    return not board.attackers_mask(not color, square) & board.pieces_mask(chess.PAWN, not color)


def levers(board: chess.Board) -> list[Lever]:
    """Pawn pushes after which the pawn attacks an enemy pawn. By square, then step."""
    out = []
    for color in _COLORS:
        step = 8 if color == chess.WHITE else -8
        enemy = board.pieces_mask(chess.PAWN, not color)
        for s in board.pieces(chess.PAWN, color):
            one = s + step
            if not 0 <= one < 64 or board.piece_at(one):
                continue
            pushes = [one]
            two = one + step
            if _rank(s, color) == 1 and not board.piece_at(two):
                pushes.append(two)
            out += [Lever(s, t, color) for t in pushes if chess.BB_PAWN_ATTACKS[color][t] & enemy]
    return sorted(out, key=lambda x: (x.square, x.to))


def bishop_pair(board: chess.Board) -> list[chess.Color]:
    """Sides with bishops on both light and dark squares, White first."""
    return [
        color
        for color in _COLORS
        if board.pieces(chess.BISHOP, color) & chess.BB_LIGHT_SQUARES
        and board.pieces(chess.BISHOP, color) & chess.BB_DARK_SQUARES
    ]


def rooks_on_seventh(board: chess.Board) -> list[Rook]:
    """Rooks on the 7th rank with the enemy king on the 8th or an enemy pawn on the 7th."""
    out = []
    for color in _COLORS:
        enemy_king = board.king(not color)
        targets = enemy_king is not None and _rank(enemy_king, color) == 7
        targets = targets or 6 in _pawn_ranks(board, color, not color, list(range(8)))
        out += [
            Rook(s, color)
            for s in board.pieces(chess.ROOK, color)
            if _rank(s, color) == 6 and targets
        ]
    return sorted(out, key=lambda r: r.square)


def rooks_on_open_files(board: chess.Board) -> list[RookFile]:
    """Rooks on a file with no own pawn. `open` tells an open file from a half-open one."""
    out = []
    for color in _COLORS:
        for s in board.pieces(chess.ROOK, color):
            file = [chess.square_file(s)]
            if not _pawn_ranks(board, color, color, file):
                out.append(RookFile(s, color, not _pawn_ranks(board, color, not color, file)))
    return sorted(out, key=lambda r: r.square)


def diagonal_squares(square: chess.Square, rising: bool) -> list[chess.Square]:
    """Every square on the diagonal through `square`, itself included."""
    f, r = chess.square_file(square), chess.square_rank(square)
    step = 1 if rising else -1
    return [
        chess.square(f + i, r + step * i)
        for i in range(-7, 8)
        if 0 <= f + i <= 7 and 0 <= r + step * i <= 7
    ]


def open_diagonals(board: chess.Board) -> list[Diagonal]:
    """Bishops and queens on a diagonal of 4 or more squares with no own pawn. By square."""
    out = []
    for color in _COLORS:
        own = board.pieces(chess.PAWN, color)
        for s in board.pieces(chess.BISHOP, color) | board.pieces(chess.QUEEN, color):
            for rising in (False, True):
                line = diagonal_squares(s, rising)
                if len(line) >= 4 and not any(t in own for t in line):
                    out.append(Diagonal(s, color, rising))
    return sorted(out, key=lambda d: (d.square, d.rising))
