"""Plan terms (research c11c): development, centre, space and king shelter as plain counts.

Slow slides often turn on these, and no detector in `concepts` sees them. Each term is a count
for one side on one board. They feed offline models only. No threshold says what is good.
"""

import chess

CENTRE = chess.SquareSet([chess.D4, chess.E4, chess.D5, chess.E5])
TERMS = (
    "undeveloped",
    "centre_pawns",
    "centre_control",
    "space",
    "shelter",
    "king_files",
    "castling",
)
_HOME = {
    chess.KNIGHT: chess.SquareSet([chess.B1, chess.G1]),
    chess.BISHOP: chess.SquareSet([chess.C1, chess.F1]),
}
_SPACE_FILES = range(2, 6)
_SPACE_RANKS = range(1, 4)


def _own(square: chess.Square, color: chess.Color) -> chess.Square:
    """The square as White would see it if `color` were White."""
    return square if color == chess.WHITE else chess.square_mirror(square)


def undeveloped(board: chess.Board, color: chess.Color) -> int:
    """Knights and bishops that stand on a first square of their kind."""
    return sum(
        _own(s, color) in home for kind, home in _HOME.items() for s in board.pieces(kind, color)
    )


def centre_pawns(board: chess.Board, color: chess.Color) -> int:
    """Pawns on d4, e4, d5 or e5."""
    return len(board.pieces(chess.PAWN, color) & CENTRE)


def centre_control(board: chess.Board, color: chess.Color) -> int:
    """Attacks on d4, e4, d5 and e5, one per attacker and square."""
    return sum(len(board.attackers(color, s)) for s in CENTRE)


def space(board: chess.Board, color: chess.Color) -> int:
    """Squares on files c to f, own ranks 2 to 4, free of own pawns and enemy pawn attacks."""
    own = board.pieces(chess.PAWN, color)
    enemy = board.pieces(chess.PAWN, not color)
    count = 0
    for file in _SPACE_FILES:
        for rank in _SPACE_RANKS:
            square = _own(chess.square(file, rank), color)
            count += square not in own and not board.attackers(not color, square) & enemy
    return count


def _king_zone_files(board: chess.Board, color: chess.Color) -> tuple[int, list[int]] | None:
    king = board.king(color)
    if king is None:
        return None
    file = chess.square_file(king)
    return chess.square_rank(_own(king, color)), [
        f for f in range(file - 1, file + 2) if 0 <= f < 8
    ]


def shelter(board: chess.Board, color: chess.Color) -> int:
    """Own pawns on the king's file or next to it, one or two ranks in front of the king."""
    zone = _king_zone_files(board, color)
    if zone is None:
        return 0
    rank, files = zone
    pawns = {_own(s, color) for s in board.pieces(chess.PAWN, color)}
    return sum(chess.square(f, r) in pawns for f in files for r in (rank + 1, rank + 2) if r < 8)


def king_files(board: chess.Board, color: chess.Color) -> int:
    """Files under the king or next to it with no own pawn."""
    zone = _king_zone_files(board, color)
    if zone is None:
        return 0
    pawns = {chess.square_file(s) for s in board.pieces(chess.PAWN, color)}
    return sum(f not in pawns for f in zone[1])


def castling(board: chess.Board, color: chess.Color) -> int:
    """Castling rights left, 0 to 2."""
    sides = (board.has_kingside_castling_rights, board.has_queenside_castling_rights)
    return sum(side(color) for side in sides)


def terms(board: chess.Board, color: chess.Color) -> dict[str, int]:
    """Every term of one side, in `TERMS` order."""
    found = (undeveloped, centre_pawns, centre_control, space, shelter, king_files, castling)
    return {name: f(board, color) for name, f in zip(TERMS, found, strict=True)}
