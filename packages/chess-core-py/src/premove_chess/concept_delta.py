"""Three-board deltas (research c11): what the played move changed against the best move.

The concept EBM learns the mover's win-chance gap from these inputs. Each input is its value
on the board after the played move minus its value on the board after the best move, from
the mover's view. "own" is the mover, "opp" the opponent. Two level inputs come from the board
before the move. See `plans/research-c11-concept-ebm.md` and `plans/c11a-concept-ebm.md`.

Inputs:
- One count per detector kind (`premove_chess.slides.findings`) and side. 26 inputs.
- material: the mover's material balance in pawns.
- see: the most material the opponent wins by exchange on one mover piece (`concepts.see`).
- threats: opponent pieces the mover wins by exchange.
- check: 1 when the move gives check.
- king_attackers_own and _opp: enemy pieces that attack the king or a square next to it.
- mobility_own: the mover's pseudo-legal moves. mobility_opp: the opponent's legal moves.
- pieces and phase (levels): all pieces, and pieces other than pawns and kings.
"""

from collections.abc import Sequence

import chess

from premove_chess.concepts import see
from premove_chess.slides import _NAMES, findings, material

KINDS = tuple(_NAMES)
"""The 13 finding kinds of `slides.findings`."""
CONCEPT_INPUTS = tuple(f"{kind}_{side}" for kind in KINDS for side in ("own", "opp"))
TACTICAL_INPUTS = (
    "material",
    "see",
    "threats",
    "check",
    "king_attackers_own",
    "king_attackers_opp",
    "mobility_own",
    "mobility_opp",
)
LEVEL_INPUTS = ("pieces", "phase")
INPUTS = (*CONCEPT_INPUTS, *TACTICAL_INPUTS, *LEVEL_INPUTS)
QUIET_PLIES = 4
"""Plies of a line that must hold no capture and no check."""


def _king_attackers(board: chess.Board, color: chess.Color) -> int:
    """Enemy pieces that attack the king of `color` or a square next to it."""
    king = board.king(color)
    if king is None:
        return 0
    zone = chess.BB_SQUARES[king] | chess.BB_KING_ATTACKS[king]
    attackers = 0
    for square in chess.scan_forward(zone):
        attackers |= board.attackers_mask(not color, square)
    return chess.popcount(attackers)


def _gains(board: chess.Board, by: chess.Color) -> list[int]:
    """Exchange gains for `by` on each enemy piece other than the king."""
    enemy = board.occupied_co[not by] & ~board.kings
    return [see(board, s, by) for s in chess.scan_forward(enemy)]


def _side_values(board: chess.Board, mover: chess.Color) -> dict[str, float]:
    """Every delta input's value on one board after a move of `mover`."""
    out = dict.fromkeys(CONCEPT_INPUTS, 0.0)
    for f in findings(board):
        out[f"{f.kind}_{'own' if f.color == mover else 'opp'}"] += 1
    sign = 1 if mover == chess.WHITE else -1
    flipped = board.copy(stack=False)
    flipped.turn = mover
    out |= {
        "material": float(sign * material(board.fen())),
        "see": float(max(_gains(board, not mover), default=0)),
        "threats": float(sum(g > 0 for g in _gains(board, mover))),
        "check": float(board.is_check()),
        "king_attackers_own": float(_king_attackers(board, mover)),
        "king_attackers_opp": float(_king_attackers(board, not mover)),
        "mobility_own": float(flipped.pseudo_legal_moves.count()),
        "mobility_opp": float(board.legal_moves.count()),
    }
    return out


def _after(board: chess.Board, uci: str) -> chess.Board:
    after = board.copy(stack=False)
    after.push_uci(uci)
    return after


def delta_row(fen: str, played: str, best: str) -> dict[str, float]:
    """The input row for one move: after `played` minus after `best`, plus the levels.

    Args:
        fen: The board before the move. Its side to move is the mover.
        played: The played move in UCI.
        best: The engine's best move in UCI.

    Returns:
        One value per name in `INPUTS`, in that order.
    """
    board = chess.Board(fen)
    mover = board.turn
    after_played = _side_values(_after(board, played), mover)
    after_best = after_played if best == played else _side_values(_after(board, best), mover)
    row = {k: after_played[k] - after_best[k] for k in (*CONCEPT_INPUTS, *TACTICAL_INPUTS)}
    pieces = board.piece_map().values()
    row["pieces"] = float(len(pieces))
    row["phase"] = float(sum(p.piece_type not in (chess.PAWN, chess.KING) for p in pieces))
    return row


def quiet(fen: str, line: Sequence[str], plies: int = QUIET_PLIES) -> bool:
    """True when the first `plies` moves of `line` hold no capture and give no check.

    A shorter line is read as far as it goes.
    """
    board = chess.Board(fen)
    for uci in line[:plies]:
        move = chess.Move.from_uci(uci)
        if board.is_capture(move) or board.gives_check(move):
            return False
        board.push(move)
    return True
