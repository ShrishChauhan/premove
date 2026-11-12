"""Hand-built features for the theme classifier (E2a). LightGBM in E2b trains on them.

Board convention, as in `themes.py`. A puzzle FEN is before the opponent's last move. The
features read the position after `Moves[0]`, with the solver to move. "own" is the solver,
"opp" the other side. The first solver move is `Moves[1]`, and the line is `Moves[1:]`.
The product later passes the engine's best line, cut to the same short shape.
"""

from collections.abc import Sequence

import chess

FEATURES_VERSION = "v1"
"""Bump on any feature change, so shards from different features never mix."""

MATERIAL: dict[chess.PieceType, int] = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 0,
}
"""Pawn units, as in `themes.PIECE_VALUES`. The king never counts toward material."""

_EXCHANGE: dict[chess.PieceType, float] = {**MATERIAL, chess.KING: float("inf")}
"""Values for "attacked by a cheaper piece" and fork targets. The king is priceless there."""

_COUNTED = (chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)
_PIECES_THAT_HANG = (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)
_SLIDERS = (chess.BISHOP, chess.ROOK, chess.QUEEN)

SIDE_COLUMNS = (
    "pawns",
    "knights",
    "bishops",
    "rooks",
    "queens",
    "attacked",
    "undefended_attacked",
    "hanging",
    "pinned",
    "king_zone_attacks",
    "king_shield",
    "king_escapes",
    "back_rank_weak",
    "mobility",
)
"""Per-side columns. Each appears twice, with the `own_` and `opp_` prefix."""

POSITION_COLUMNS = (
    *(f"own_{c}" for c in SIDE_COLUMNS),
    *(f"opp_{c}" for c in SIDE_COLUMNS),
    "material_diff",
    "phase_material",
    "own_in_check",
    "own_checks",
    "own_captures",
)
MOVE_COLUMNS = (
    "move_piece",
    "move_capture_value",
    "move_is_check",
    "move_checkers",
    "move_is_promotion",
    "move_is_castling",
    "move_is_mate",
    "move_targets",
    "move_valuable_targets",
    "move_discovered_targets",
    "move_piece_hanging",
    "opp_pinned_after",
    "opp_hanging_after",
    "opp_king_escapes_after",
)
LINE_COLUMNS = (
    "line_solver_moves",
    "line_captures",
    "line_checks",
    "line_promotions",
    "line_ends_in_mate",
    "line_material_gain",
)
FEATURE_COLUMNS: tuple[str, ...] = POSITION_COLUMNS + MOVE_COLUMNS + LINE_COLUMNS
"""All 53 feature columns, in output order. E2b trains on these and nothing else."""


def _hangs(board: chess.Board, square: chess.Square) -> bool:
    """Attacked, and undefended or attacked by a cheaper piece. Same rule as `themes.py`."""
    color = board.color_at(square)
    if color is None:
        return False
    attackers = board.attackers(not color, square)
    if not attackers:
        return False
    value = _EXCHANGE[board.piece_type_at(square) or chess.PAWN]
    cheapest = min(_EXCHANGE[board.piece_type_at(s) or chess.PAWN] for s in attackers)
    return not board.attackers(color, square) or cheapest < value


def _material(board: chess.Board, color: chess.Color) -> int:
    return sum(MATERIAL[pt] * len(board.pieces(pt, color)) for pt in _COUNTED)


def _front_squares(king: chess.Square, color: chess.Color) -> list[chess.Square]:
    """The up to three squares directly in front of the king, toward the other side."""
    rank = chess.square_rank(king) + (1 if color == chess.WHITE else -1)
    if not 0 <= rank <= 7:
        return []
    file = chess.square_file(king)
    return [chess.square(f, rank) for f in range(max(0, file - 1), min(7, file + 1) + 1)]


def _king_escapes(board: chess.Board, color: chess.Color) -> int:
    """Squares next to the king that hold no own piece and that the other side does not attack."""
    king = board.king(color)
    if king is None:
        return 0
    return sum(
        1
        for s in chess.SquareSet(chess.BB_KING_ATTACKS[king])
        if board.color_at(s) != color and not board.is_attacked_by(not color, s)
    )


def _mobility(board: chess.Board, color: chess.Color) -> int:
    """Pseudo-legal moves for `color`, as if it were to move."""
    if board.turn != color:
        board = board.copy(stack=False)
        board.turn = color
        board.ep_square = None
    return board.pseudo_legal_moves.count()


def _side(board: chess.Board, color: chess.Color) -> dict[str, int]:
    pieces = chess.SquareSet(board.occupied_co[color] & ~board.kings)
    attacked = [s for s in pieces if board.is_attacked_by(not color, s)]
    king = board.king(color)
    assert king is not None
    zone = chess.SquareSet(chess.BB_KING_ATTACKS[king] | chess.BB_SQUARES[king])
    front = _front_squares(king, color)
    on_back_rank = chess.square_rank(king) == (0 if color == chess.WHITE else 7)
    return {
        "pawns": len(board.pieces(chess.PAWN, color)),
        "knights": len(board.pieces(chess.KNIGHT, color)),
        "bishops": len(board.pieces(chess.BISHOP, color)),
        "rooks": len(board.pieces(chess.ROOK, color)),
        "queens": len(board.pieces(chess.QUEEN, color)),
        "attacked": len(attacked),
        "undefended_attacked": sum(1 for s in attacked if not board.attackers(color, s)),
        "hanging": sum(
            1 for s in attacked if board.piece_type_at(s) in _PIECES_THAT_HANG and _hangs(board, s)
        ),
        "pinned": sum(1 for s in pieces if board.is_pinned(color, s)),
        "king_zone_attacks": sum(1 for s in zone if board.is_attacked_by(not color, s)),
        "king_shield": sum(1 for s in front if board.piece_at(s) == chess.Piece(chess.PAWN, color)),
        "king_escapes": _king_escapes(board, color),
        "back_rank_weak": int(on_back_rank and all(board.color_at(s) == color for s in front)),
        "mobility": _mobility(board, color),
    }


def _position(board: chess.Board) -> dict[str, int]:
    own, opp = board.turn, not board.turn
    out = {f"own_{k}": v for k, v in _side(board, own).items()}
    out |= {f"opp_{k}": v for k, v in _side(board, opp).items()}
    legal = list(board.legal_moves)
    out |= {
        "material_diff": _material(board, own) - _material(board, opp),
        "phase_material": sum(
            MATERIAL[pt] * len(board.pieces(pt, c))
            for pt in _PIECES_THAT_HANG
            for c in chess.COLORS
        ),
        "own_in_check": int(board.is_check()),
        "own_checks": sum(1 for m in legal if board.gives_check(m)),
        "own_captures": sum(1 for m in legal if board.is_capture(m)),
    }
    return out


def _move(before: chess.Board, move: chess.Move, after: chess.Board) -> dict[str, int]:
    solver, opp, to = before.turn, not before.turn, move.to_square
    mover = after.piece_type_at(to)
    assert mover is not None
    if before.is_en_passant(move):
        captured = MATERIAL[chess.PAWN]
    else:
        captured = MATERIAL[before.piece_type_at(to) or chess.KING]
    targets = chess.SquareSet(after.attacks(to) & after.occupied_co[opp])
    valuable = [
        t
        for t in targets
        if after.piece_type_at(t) == chess.KING
        or _EXCHANGE[after.piece_type_at(t) or chess.PAWN] > _EXCHANGE[mover]
        or not after.attackers(opp, t)
    ]
    discovered: set[chess.Square] = set()
    for piece_type in _SLIDERS:
        for slider in after.pieces(piece_type, solver):
            if slider == to:
                continue
            for t in chess.SquareSet(after.attacks(slider) & after.occupied_co[opp]):
                if chess.BB_SQUARES[move.from_square] & chess.between(slider, t):
                    discovered.add(t)
    opp_after = _side(after, opp)
    return {
        "move_piece": before.piece_type_at(move.from_square) or 0,
        "move_capture_value": captured,
        "move_is_check": int(after.is_check()),
        "move_checkers": len(after.checkers()),
        "move_is_promotion": int(move.promotion is not None),
        "move_is_castling": int(before.is_castling(move)),
        "move_is_mate": int(after.is_checkmate()),
        "move_targets": len(targets),
        "move_valuable_targets": len(valuable),
        "move_discovered_targets": len(discovered),
        "move_piece_hanging": int(mover != chess.KING and _hangs(after, to)),
        "opp_pinned_after": opp_after["pinned"],
        "opp_hanging_after": opp_after["hanging"],
        "opp_king_escapes_after": opp_after["king_escapes"],
    }


def _play(board: chess.Board, uci: str, ply: int) -> chess.Move:
    try:
        move = chess.Move.from_uci(uci)
    except ValueError:
        move = chess.Move.null()
    if not move or not board.is_legal(move):
        raise ValueError(f"illegal move at ply {ply}")
    return move


def _line(board: chess.Board, line: Sequence[str], first_ply: int) -> dict[str, int]:
    solver = board.turn
    start = _material(board, solver) - _material(board, not solver)
    board = board.copy(stack=False)
    out = dict.fromkeys(LINE_COLUMNS, 0)
    for n, uci in enumerate(line, first_ply):
        move = _play(board, uci, n)
        if board.turn == solver:
            out["line_solver_moves"] += 1
            out["line_captures"] += int(board.is_capture(move))
            out["line_checks"] += int(board.gives_check(move))
            out["line_promotions"] += int(move.promotion is not None)
        board.push(move)
    out["line_ends_in_mate"] = int(board.is_checkmate() and board.turn != solver)
    end = _material(board, solver) - _material(board, not solver)
    out["line_material_gain"] = end - start
    return out


def _features(board: chess.Board, line: Sequence[str], first_ply: int) -> dict[str, int]:
    out = _position(board)
    if not line:
        return out | dict.fromkeys(MOVE_COLUMNS + LINE_COLUMNS, 0)
    line_out = _line(board, line, first_ply)
    move = _play(board, line[0], first_ply)
    after = board.copy(stack=False)
    after.push(move)
    return out | _move(board, move, after) | line_out


def line_features(board: chess.Board, line: Sequence[str]) -> dict[str, int]:
    """Compute the 53 features for a position and a line.

    Args:
        board: The position with the solver to move. It is not changed.
        line: UCI moves, solver first. Empty gives 0 for every move and line column.

    Returns:
        One int per name in `FEATURE_COLUMNS`, in that order.

    Raises:
        ValueError: A move is not legal. The message names the ply, never the position.
    """
    return _features(board, line, 1)


def puzzle_features(fen: str, moves: str | Sequence[str]) -> dict[str, int]:
    """Compute the 53 features for a Lichess puzzle. Plays `Moves[0]` first.

    Args:
        fen: The Lichess puzzle FEN, before the opponent's last move.
        moves: The Lichess `Moves` field, as one space-separated string or a list.

    Returns:
        One int per name in `FEATURE_COLUMNS`, in that order.

    Raises:
        ValueError: The FEN is invalid or a move is not legal. The message holds no position.
    """
    moves = moves.split() if isinstance(moves, str) else list(moves)
    try:
        board = chess.Board(fen)
    except ValueError:
        raise ValueError("invalid FEN") from None
    if moves:
        board.push(_play(board, moves[0], 1))
    return _features(board, moves[1:], 2)


def position_features(fen: str) -> dict[str, int]:
    """Board features of one position from the side to move: the `POSITION_COLUMNS`.

    Args:
        fen: A position with both kings.

    Returns:
        One integer per name in `POSITION_COLUMNS`.
    """
    return _position(chess.Board(fen))
