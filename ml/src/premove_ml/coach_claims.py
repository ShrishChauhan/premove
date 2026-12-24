"""Typed claims and their check by code: the second stage of the coach judge (E7).

ACT-Eval splits commentary into atomic claims and checks each one with chess tools. Here a
judge LLM only rewrites each sentence as typed claims in JSON. It never says true or false.
This module checks each claim with python-chess and an engine oracle.

Verdicts: correct, incorrect, or unverifiable. A claim is unverifiable when its type is
`other` or unknown, or a field is missing or malformed. Claims that leave out `when` or
`move` are checked against both boards or the played move, so the check is lenient.

Reasoning claims (v2) say why a move helps: `defends`, `threat`, `prevents` and `purpose`.
Any claim also takes `reason: true` when the text gives it as a reason. A `threat` gives the
threatening side the move with a null move, so it is unverifiable when the side that passes
is in check.

The grounded claim check (`premove_chess.coach_check`) and this judge share the facts code.
So the grounded arm after the claim check scores optimistically. The card says so.

Two-key rule (G1a): `hanging`, `pin` and `discovered` are checked without the facts' relation
code. A hanging claim plays each legal capture and the verifier's reply line and counts the
material. A pin claim removes the pinned piece and asks whether the pinner then attacks the
piece behind. A discovered claim compares the slider's attacks before and after the move.
"""

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

import chess

from premove_chess import INACCURACY_DROP, Color, Mate
from premove_chess.coach_facts import (
    BEST_DROP,
    LASTING_PLIES,
    LINE_PLIES,
    Oracle,
    castling_gained,
    connects,
    develops,
    evaluate,
    material_gain,
    settled_line,
)
from premove_chess.tablebase import Outcome, Tablebase, flip, probe
from premove_chess.themes import THEMES, tag_line
from premove_chess.win_chance import mover_drop, win_chance

type Verdict = Literal["correct", "incorrect", "unverifiable"]

CLAIM_TYPES = (
    "piece_on",
    "attacks",
    "hanging",
    "pin",
    "discovered",
    "fork",
    "skewer",
    "battery",
    "sole_defender",
    "overloaded",
    "blocks",
    "check",
    "capture",
    "mate_in",
    "best_move",
    "move_quality",
    "eval",
    "result",
    "line",
    "material",
    "theme",
    "defends",
    "threat",
    "prevents",
    "refutes",
    "purpose",
    "missed",
    "other",
)
REASON_TYPES = ("defends", "threat", "prevents", "refutes", "purpose")
"""Claim types that say why a move helps. Any claim with `reason: true` is a reason too."""
PURPOSES = (
    "develops",
    "connects_rooks",
    "prepares_castling",
    "controls",
    "trades",
    "bishop_pair",
    "open_file",
    "next",
    "castles",
    "unpins",
    "luft",
    "tempo",
    "poison",
    "pinned_taker",
    "passer",
    "pushes_passer",
    "lever",
    "outpost",
    "seventh",
    "half_open",
    "space",
    "stops",
    "centre",
    "prepares_push",
    "support",
    "support_piece",
    "press",
    "diagonal",
    "cover",
    "avoids_trade",
    "opens_file",
    "regroups",
    "doubles",
    "own_doubled",
)
"""Purposes code can check. Any other purpose is unverifiable."""
MAX_LINE_PLIES = 6
"""A line claim is checked for its first 6 plies."""
BETTER, WORSE = 55.0, 45.0
"""Win chance bounds for "better" and "worse". "Equal" is 40 to 60."""
TABLEBASE_WIN, TABLEBASE_LOSS, TABLEBASE_DRAW_SLACK = 70.0, 30.0, 15.0
"""With a tablebase result, a stated win chance must be at least 70 for a win, at most 30 for
a loss, and within 15 points of 50 for a draw (G2b)."""
_TABLEBASE_STATES: dict[str, Outcome] = {
    "better": "win",
    "winning": "win",
    "advantage": "win",
    "worse": "loss",
    "losing": "loss",
    "disadvantage": "loss",
    "equal": "draw",
    "balanced": "draw",
    "drawn": "draw",
    "draw": "draw",
}
WIN_CHANCE_SLACK = 10.0
"""A stated win chance within 10 points of the verifier's counts as correct."""
COST_SLACK = 5.0
"""A stated cost in win-chance points within 5 points of the verifier's drop is correct."""
QUALITY_SLACK = 2.0
"""A move quality claim within 2 points of the class bounds counts as correct."""
_QUALITY_RANGES = {
    "best": (-100.0, float(BEST_DROP)),
    "good": (-100.0, 5.0),
    "inaccuracy": (5.0, 10.0),
    "mistake": (10.0, 15.0),
    "blunder": (15.0, 101.0),
}
_THEME_NAMES = {re.sub(r"[^a-z0-9]", "", t.lower()): t for t in THEMES}


@dataclass(frozen=True)
class Claim:
    """One typed claim from the judge, with its 1-based sentence number."""

    sentence: int
    type: str
    fields: dict[str, Any]


class _Malformed(Exception):
    pass


def parse_claims(text: str) -> tuple[list[Claim], bool]:
    """Read the judge's JSON answer.

    Returns:
        The claims, and False when the answer is not the expected JSON object.
    """
    body = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text.strip())
    try:
        data = json.loads(body)
    except ValueError:
        return [], False
    items = data.get("claims") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return [], False
    out = []
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("type"), str):
            continue
        sentence = item.get("sentence", 0)
        fields = {k: v for k, v in item.items() if k not in ("sentence", "type")}
        out.append(Claim(sentence if isinstance(sentence, int) else -1, item["type"], fields))
    return out, True


SQUARE_FIELDS = ("square", "target", "pinner", "pinned", "behind", "slider", "front", "defender")
SQUARE_LIST_FIELDS = ("targets", "pieces")
PIECE_FIELDS = ("piece",)
_SAN_PIECES = {"K": "king", "Q": "queen", "R": "rook", "B": "bishop", "N": "knight"}


def _named(text: str) -> tuple[set[str], set[str]]:
    """The squares and piece types a sentence names. A SAN move names its destination and piece."""
    squares: set[str] = set(re.findall(r"[a-h][1-8]", text))
    words = {w.rstrip("s") for w in re.findall(r"[a-z]+", text.lower())}
    pieces = {p for p in chess.PIECE_NAMES[1:] if p is not None and p in words}
    for letter, square in re.findall(r"\b([KQRBN]?)[a-h]?[1-8]?x?([a-h][1-8])", text):
        squares.add(square)
        pieces.add(_SAN_PIECES.get(letter, "pawn"))
    return squares, pieces


def guard_claims(claims: Sequence[Claim], sentences: Sequence[str]) -> list[Claim]:
    """Drop each square or piece field its sentence does not name (v10).

    The judge read the board and added origin squares and captured pieces the text never
    stated (G2f3). A claim that loses a needed field turns unverifiable.
    """
    out = []
    for claim in claims:
        inside = 1 <= claim.sentence <= len(sentences)
        squares, pieces = _named(sentences[claim.sentence - 1] if inside else " ".join(sentences))
        fields: dict[str, Any] = {}
        for key, value in claim.fields.items():
            if key in SQUARE_FIELDS and str(value).lower() not in squares:
                continue
            if key in PIECE_FIELDS and str(value).lower() not in pieces:
                continue
            if key in SQUARE_LIST_FIELDS and isinstance(value, list):
                value = [v for v in value if str(v).lower() in squares]
                if not value:
                    continue
            fields[key] = value
        out.append(claim if fields == claim.fields else Claim(claim.sentence, claim.type, fields))
    return out


def _boards(fen: str, move: chess.Move, when: Any) -> list[chess.Board]:
    before = chess.Board(fen)
    after = before.copy(stack=False)
    after.push(move)
    if when == "before":
        return [before]
    if when == "after":
        return [after]
    return [before, after]


def _square(value: Any) -> chess.Square:
    try:
        return chess.parse_square(str(value).lower())
    except ValueError:
        raise _Malformed from None


def _color(value: Any) -> chess.Color:
    if str(value).lower() not in ("white", "black"):
        raise _Malformed
    return str(value).lower() == "white"


def clean_san(san: Any) -> str:
    """A SAN move without move numbers, dots, markdown or marks. `**40...Rxh6#!**` gives `Rxh6#`."""
    text = re.sub(r"[*_`]", "", str(san)).strip()
    text = re.sub(r"^\d*\.*\s*", "", text)
    return text.rstrip("!?")


def _named_move(fen: str, played: chess.Move, san: Any) -> tuple[chess.Board, chess.Move] | None:
    """The board and move a claim names. None when the move is legal on neither board."""
    before = chess.Board(fen)
    if san is None:
        return before, played
    after = before.copy(stack=False)
    after.push(played)
    for board in (before, after):
        try:
            return board, board.parse_san(clean_san(san))
        except ValueError:
            continue
    return None


def _drop(oracle: Oracle, board: chess.Board, move: chess.Move) -> float:
    best, _ = evaluate(oracle, board.fen())
    nxt = board.copy(stack=False)
    nxt.push(move)
    now, _ = evaluate(oracle, nxt.fen())
    return mover_drop(board.fen(), best, now)


def _mate_winner(value: Mate, board: chess.Board) -> chess.Color:
    if value.mate == 0:
        return not board.turn
    return value.mate > 0


def _verdict(ok: bool) -> Verdict:
    return "correct" if ok else "incorrect"


def is_reason(claim: Mapping[str, Any]) -> bool:
    """A stored claim says why: its type is a reason type or it carries `reason: true`."""
    return claim["type"] in REASON_TYPES or claim.get("fields", {}).get("reason") is True


def _threat_wins(board: chess.Board, san: Any, oracle: Oracle) -> bool | None:
    """Whether the side to move wins material or mates with `san`. None when it is illegal.

    Material counts over the move and the verifier's reply line.
    """
    try:
        move = board.parse_san(clean_san(san))
    except ValueError:
        return None
    nxt = board.copy(stack=False)
    nxt.push(move)
    value, reply = evaluate(oracle, nxt.fen())
    if isinstance(value, Mate) and _mate_winner(value, nxt) == board.turn:
        return True
    return material_gain(board.fen(), [move.uci(), *reply[:LINE_PLIES]]) > 0


def _passed(board: chess.Board) -> chess.Board:
    """The board with the other side to move. Malformed when the side to move is in check."""
    if board.is_check():
        raise _Malformed
    board = board.copy(stack=False)
    board.push(chess.Move.null())
    return board


REFUTE_SLACK = 5.0
"""A refuting reply: forbidding it must raise the mover's win chance by this much (G2e2)."""


def _check_refutes(f: Mapping[str, Any], after: chess.Board, oracle: Oracle) -> Verdict:
    """The reply refutes the played move: forbid it and the mover stands better."""
    forbid = getattr(oracle, "analyse_without", None)
    if forbid is None:
        return "unverifiable"
    try:
        reply = after.parse_san(clean_san(f.get("move")))
    except ValueError:
        return "incorrect"
    turn: Color = "white" if after.turn == chess.WHITE else "black"
    with_reply = win_chance(evaluate(oracle, after.fen())[0], turn)
    without = win_chance(forbid(after.fen(), reply.uci())[0], turn)
    if after.turn == chess.WHITE:  # Black moved, so Black's win chance counts.
        with_reply, without = 100 - with_reply, 100 - without
    return _verdict(without - with_reply >= REFUTE_SLACK)


def _even_trade(board: chess.Board, square: chess.Square) -> bool:
    """Whether a man of the side to move can take a piece of equal value on the square."""
    target = board.piece_type_at(square) or chess.PAWN
    return target != chess.PAWN and any(
        m.to_square == square
        and _VALUES[board.piece_type_at(m.from_square) or chess.PAWN] == _VALUES[target]
        for m in board.generate_legal_captures()
    )


def _held(board: chess.Board, color: chess.Color, square: chess.Square) -> bool:
    """Whether an enemy slider looks through the man at the king or at a man it could win.

    Taking the man off the board shows it: a slider then attacks a man it did not attack before.
    It wins a man worth more than itself, or one without a guard.
    """
    bare = board.copy(stack=False)
    bare.remove_piece_at(square)
    for s, piece in bare.piece_map().items():
        if piece.color != color:
            continue
        for slider in bare.attackers(not color, s) & ~board.attackers(not color, s):
            taker = _VALUES[board.piece_type_at(slider) or chess.PAWN]
            if _VALUES[piece.piece_type] > taker or not bare.attackers(color, s):
                return True
    return False


def _free_path(board: chess.Board, square: chess.Square) -> bool:
    """Whether the man is a pawn that no pawn can stop, by walking it to the last rank."""
    piece = board.piece_at(square)
    if piece is None or piece.piece_type != chess.PAWN:
        return False
    step = 8 if piece.color == chess.WHITE else -8
    enemy = board.pieces(chess.PAWN, not piece.color)
    ahead = square + step
    while 0 <= ahead < 64:
        if board.piece_type_at(ahead) == chess.PAWN:
            return False
        beside = [s for s in (ahead - 1, ahead + 1) if chess.square_distance(s, ahead) == 1]
        if any(s in enemy for s in beside):
            return False
        ahead += step
    return True


def _good_square(purpose: str, board: chess.Board, after: chess.Board, move: chess.Move) -> bool:
    """Squares of knights, rooks and pawns, read from bitboards seen from White's side."""
    if board.turn == chess.BLACK:
        flip = chess.Move(
            chess.square_mirror(move.from_square), chess.square_mirror(move.to_square)
        )
        return _good_square(purpose, board.mirror(), after.mirror(), flip)
    to, kind = move.to_square, after.piece_type_at(move.to_square)
    ours, theirs = (int(after.pieces(chess.PAWN, c)) for c in (chess.WHITE, chess.BLACK))
    file, rank = chess.BB_FILES[chess.square_file(to)], chess.square_rank(to)
    if purpose == "half_open":
        return kind == chess.ROOK and bool(theirs & file) and not ours & file
    if purpose == "seventh":
        back = after.pieces(chess.KING, chess.BLACK) & chess.BB_RANK_8
        return kind == chess.ROOK and rank == 6 and bool(back or theirs & chess.BB_RANK_7)
    if purpose == "outpost":
        ahead = sum(chess.BB_RANKS[r] for r in range(rank + 1, 8))
        beside = sum(chess.BB_FILES[f] for f in range(8) if abs(f - chess.square_file(to)) == 1)
        guard = chess.BB_PAWN_ATTACKS[chess.BLACK][to] & ours
        return (
            kind == chess.KNIGHT and 3 <= rank <= 5 and bool(guard) and not theirs & ahead & beside
        )

    if purpose == "centre":
        centre = chess.BB_D4 | chess.BB_E4 | chess.BB_D5 | chess.BB_E5
        bears = chess.BB_SQUARES[to] | chess.BB_PAWN_ATTACKS[chess.WHITE][to]
        return kind == chess.PAWN and bool(centre & bears)

    def reach(pawns: int) -> int:
        left, right = (pawns & ~chess.BB_FILE_A) << 7, (pawns & ~chess.BB_FILE_H) << 9
        return (left | right) & sum(chess.BB_RANKS[r] for r in range(4, 8))

    before = int(board.pieces(chess.PAWN, chess.WHITE))
    return kind == chess.PAWN and rank >= 3 and bool(reach(ours) & ~reach(before))


def _pawn_work(
    purpose: str, board: chess.Board, after: chess.Board, move: chess.Move, target: chess.Square
) -> bool:
    """A needed guard, a new attacker of a weak pawn, or an opened diagonal, by tracing rays."""
    us, to = board.turn, move.to_square
    man = after.piece_at(target)
    if man is None or board.is_capture(move):
        return False

    def bears(position: chess.Board, color: chess.Color) -> int:
        """Men of `color` that could take on the target if an enemy man stood there."""
        probe = position.copy(stack=False)
        probe.set_piece_at(target, chess.Piece(chess.PAWN, not color))
        return sum(
            target in probe.attacks(s) for s, p in probe.piece_map().items() if p.color == color
        )

    if purpose == "diagonal":
        if man.color != us or man.piece_type not in (chess.BISHOP, chess.QUEEN) or target == to:
            return False
        file, rank = chess.square_file(target), chess.square_rank(target)
        lines = chess.SquareSet(
            s
            for s in chess.SQUARES
            if abs(chess.square_file(s) - file) == abs(chess.square_rank(s) - rank) != 0
        )
        gained = len(after.attacks(target) & lines) - len(board.attacks(target) & lines)
        return gained >= 2
    if target not in after.attacks(to):
        return False
    if purpose == "support_piece":
        worth = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
        price = worth.get(man.piece_type, 0)
        hits = [
            worth.get(p.piece_type, 99)
            for s, p in board.piece_map().items()
            if p.color != us and target in board.attacks(s)
        ]
        needed = bool(hits) and len(hits) >= bears(board, us) and min(hits) >= price
        return man.color == us and price > 1 and needed and bears(after, us) > 0
    if man.piece_type != chess.PAWN:
        return False
    if purpose == "support":
        needed = bears(board, not us) >= bears(board, us) and bears(board, not us) > 0
        return man.color == us and needed and bears(after, us) > 0
    attackers, guards = bears(after, us), bears(after, not us)
    return man.color != us and (guards == 0 or (attackers >= 2 and attackers >= guards))


def _doubled(board: chess.Board, color: chess.Color, file: int) -> bool:
    return len(board.pieces(chess.PAWN, color) & chess.BB_FILES[file]) > 1


def _check_reopened(
    purpose: str,
    f: Mapping[str, Any],
    board: chess.Board,
    after: chess.Board,
    move: chess.Move,
) -> Verdict:
    """The ideas brought back in c22: trades avoided, files that open, routes, doubled pawns."""
    us, start, to = board.turn, move.from_square, move.to_square
    if purpose == "avoids_trade":
        return _verdict(_even_trade(_passed(board), start) and not _even_trade(after, to))
    if purpose == "regroups":
        man = board.piece_type_at(start) in (chess.KNIGHT, chess.BISHOP)
        return _verdict(man and not board.is_capture(move) and after.color_at(to) == us)
    file = chess.FILE_NAMES.index(str(f["file"]))
    if purpose == "own_doubled":
        return _verdict(_doubled(after, us, file) and not _doubled(board, us, file))
    if purpose == "doubles":
        for reply in after.legal_moves:
            if reply.to_square == to and after.piece_type_at(reply.from_square) == chess.PAWN:
                end = after.copy(stack=False)
                end.push(reply)
                if _doubled(end, not us, file) and not _doubled(board, not us, file):
                    return "correct"
        return "incorrect"
    column = chess.BB_FILES[file]
    before, now = (bool(b.pieces(chess.PAWN, us) & column) for b in (board, after))
    return _verdict(before and not now)


def _check_positional(
    purpose: str, f: Mapping[str, Any], board: chess.Board, move: chess.Move, oracle: Oracle
) -> Verdict:
    """The purposes of `coach_reasons`, checked with no detector code (c16g)."""
    us, to = board.turn, move.to_square
    after = board.copy(stack=False)
    after.push(move)
    if purpose == "trades":
        ok = _even_trade(after, to)
        if board.is_capture(move):
            taker, taken = board.piece_type_at(move.from_square), board.piece_type_at(to)
            return _verdict(_VALUES[taker or chess.PAWN] == _VALUES[taken or chess.PAWN])
        if not ok and not after.is_check():
            free = _passed(after)
            ok = any(_even_trade(free, s) for s in free.attacks(to))
        return _verdict(ok)
    if purpose == "bishop_pair":
        pairs = [len(b.pieces(chess.BISHOP, us)) == 2 for b in (board, after)]
        return _verdict(board.is_capture(move) and any(pairs))
    if purpose == "open_file":
        file = chess.BB_FILES[chess.square_file(to)]
        return _verdict(after.piece_type_at(to) == chess.ROOK and not after.pawns & file)
    if purpose == "castles":
        return _verdict(board.is_castling(move))
    if purpose == "unpins":
        target = _square(f.get("target"))
        return _verdict(_held(board, us, target) and not _held(after, us, target))
    if purpose == "cover":
        squares, home = [_square(s) for s in f["squares"]], after.king(us)
        guard = [
            [bool(b.attackers(us, s) & b.pieces(chess.PAWN, us)) for s in squares]
            for b in (board, after)
        ]
        near = home is not None and all(chess.square_distance(s, home) <= 2 for s in squares)
        return _verdict(bool(squares) and near and all(guard[0]) and not any(guard[1]))
    if purpose == "luft":
        king, out = board.king(us), _square(f.get("square"))
        step = chess.Move(king if king is not None else out, out)
        free = _passed(after)
        return _verdict(step in free.legal_moves and step not in board.legal_moves)
    if purpose == "tempo":
        stay = _square(f.get("target"))
        _, line = evaluate(oracle, after.fen())
        moved = bool(line) and chess.Move.from_uci(line[0]).from_square == stay
        return _verdict(moved or _wins_piece(_passed(after), stay, oracle))
    if purpose in ("avoids_trade", "opens_file", "regroups", "doubles", "own_doubled"):
        return _check_reopened(purpose, f, board, after, move)
    if purpose in ("outpost", "seventh", "half_open", "space", "centre"):
        _, line = evaluate(oracle, after.fen())
        taken = bool(line) and chess.Move.from_uci(line[0]).to_square == to
        return _verdict(_good_square(purpose, board, after, move) and not taken)
    if purpose in ("support", "support_piece", "press", "diagonal"):
        _, line = evaluate(oracle, after.fen())
        taken = bool(line) and chess.Move.from_uci(line[0]).to_square == to
        return _verdict(_pawn_work(purpose, board, after, move, _square(f["target"])) and not taken)
    if purpose == "lever":
        target = _square(f.get("target"))
        pawns = after.pieces(chess.PAWN, us) & after.attackers(us, target)
        return _verdict(to in pawns and target in after.pieces(chess.PAWN, not us))
    if purpose == "pushes_passer":
        walks = chess.square_file(move.from_square) == chess.square_file(to)
        return _verdict(walks and _free_path(board, move.from_square))
    if purpose == "passer":
        target = _square(f.get("target"))
        old = move.from_square if target == to else target
        _, line = evaluate(oracle, after.fen())
        taken = any(chess.Move.from_uci(u).to_square == target for u in line[:1])
        was = old in board.pieces(chess.PAWN, us) and _free_path(board, old)
        return _verdict(_free_path(after, target) and not was and not taken)
    if purpose == "pinned_taker":
        taker = _square(f.get("target"))
        takes = any(m.from_square == taker and m.to_square == to for m in after.legal_moves)
        return _verdict(to in after.attacks(taker) and not takes)
    if purpose == "stops":
        # The wish was sound before the move, costs material after it, and the material stays won.
        wish = clean_san(f.get("wish"))
        try:
            early, late = _passed(board).parse_san(wish), after.parse_san(wish)
        except ValueError:
            return "incorrect"
        sound = _drop(oracle, _passed(board), early) < INACCURACY_DROP
        tried = after.copy(stack=False)
        tried.push(late)
        wins = _wins_piece(tried, late.to_square, oracle, pawns=True)
        return _verdict(sound and wins and _drop(oracle, after, late) >= INACCURACY_DROP)
    if purpose == "prepares_push":
        # The push cost material before the move, and is sound once the move is played.
        wish, free = clean_san(f.get("push")), _passed(after)
        try:
            early, late = board.parse_san(wish), free.parse_san(wish)
        except ValueError:
            return "incorrect"
        tried = board.copy(stack=False)
        tried.push(early)
        lost = _wins_piece(tried, early.to_square, oracle, pawns=True)
        cost = _drop(oracle, board, early) >= INACCURACY_DROP
        return _verdict(lost and cost and _drop(oracle, free, late) < INACCURACY_DROP)
    if purpose == "poison":
        try:
            capture = after.parse_san(clean_san(f.get("capture")))
        except ValueError:
            return "incorrect"
        if _drop(oracle, after, capture) >= INACCURACY_DROP:
            return "correct"
        # Already lost before the capture: it is still unsafe when it leaves them lost.
        settled = after.copy(stack=False)
        settled.push(capture)
        turn: Color = "white" if us == chess.WHITE else "black"
        value, _ = evaluate(oracle, settled.fen())
        white = win_chance(value, "white")
        return _verdict((white if turn == "white" else 100 - white) >= 90)
    san = f.get("follow")
    free = _passed(after)
    try:
        follow = free.parse_san(clean_san(san))
    except ValueError:
        return "incorrect"
    if f.get("why") and not _has_purpose(str(f["why"]), free, follow):
        return "incorrect"
    # "Can follow up with" claims a good move, not the best one.
    return _verdict(_drop(oracle, free, follow) < INACCURACY_DROP)


def _has_purpose(why: str, board: chess.Board, follow: chess.Move) -> bool:
    """The clause of a follow-up, read from its SAN and the replies."""
    san, home = board.san(follow), chess.square_name(follow.from_square)
    if why in ("mates", "castles"):
        return san.endswith("#") if why == "mates" else san.startswith("O-O")
    if why == "pushes_passer":
        return "x" not in san and _free_path(board, follow.from_square)
    if why == "centre":
        return san[:2] in ("d4", "e4", "d5", "e5") or san[1:4] in ("xd4", "xe4", "xd5", "xe5")
    if why == "develops":
        return home[1] in "18" and home[0] in {"N": "bg", "B": "cf"}.get(san[0], "")
    if why == "trades":
        gone = board.piece_type_at(follow.to_square)
        after = board.copy(stack=False)
        after.push(follow)
        back = any(m.to_square == follow.to_square for m in after.legal_moves)
        ours = board.piece_type_at(follow.from_square)
        return bool(gone and ours and back and _VALUES[gone] == _VALUES[ours])
    return False


def _check_reason(claim: Claim, fen: str, played: chess.Move, oracle: Oracle) -> Verdict:
    f = claim.fields
    before = chess.Board(fen)
    after = before.copy(stack=False)
    after.push(played)
    if claim.type == "defends":
        square, target = _square(f.get("square")), _square(f.get("target"))
        return _verdict(
            any(
                (p := b.piece_at(square)) is not None
                and (t := b.piece_at(target)) is not None
                and t.color == p.color
                and target in b.attacks(square)
                for b in _boards(fen, played, f.get("when"))
            )
        )
    if claim.type == "threat":
        # The threat of the side to move on neither board: it gets the move by a null move.
        color = _color(f.get("color"))
        board = _passed(after if color == before.turn else before)
        return _verdict(bool(_threat_wins(board, f.get("move"), oracle)))
    if claim.type == "refutes":
        return _check_refutes(f, after, oracle)
    if claim.type == "prevents":
        threat = f.get("threat")
        if not _threat_wins(_passed(before), threat, oracle):
            return "incorrect"
        return _verdict(not _threat_wins(after, threat, oracle))
    purpose = str(f.get("purpose", "")).lower()
    named = _named_move(fen, played, f.get("move"))
    if purpose not in PURPOSES:
        return "unverifiable"
    if named is None:
        return "incorrect"
    board, move = named
    if purpose == "develops":
        return _verdict(develops(board, move))
    if purpose == "connects_rooks":
        return _verdict(bool(connects(board, move)))
    if purpose == "prepares_castling":
        return _verdict(bool(castling_gained(board, move)))
    if purpose in PURPOSES[4:]:
        return _check_positional(purpose, f, board, move, oracle)
    if "square" not in f:
        raise _Malformed
    nxt = board.copy(stack=False)
    nxt.push(move)
    return _verdict(_square(f["square"]) in nxt.attacks(move.to_square))


_VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 100,
}
_HANG_TYPES = (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)


def _wins_piece(
    board: chess.Board, square: chess.Square, oracle: Oracle, pawns: bool = False
) -> bool:
    """The other side wins the piece on `square` by a legal capture and the verifier's line.

    The capturing side must be able to move next. When the piece's own side is to move, it
    passes with a null move, unless it is in check: then nothing can be won now.
    """
    piece = board.piece_at(square)
    if piece is None or piece.piece_type not in (*_HANG_TYPES, *([chess.PAWN] if pawns else [])):
        return False
    if board.turn == piece.color:
        if board.is_check():
            return False
        board = board.copy(stack=False)
        board.push(chess.Move.null())
    for move in board.legal_moves:
        if move.to_square != square:
            continue
        taken = board.copy(stack=False)
        taken.push(move)
        _, reply = evaluate(oracle, taken.fen())
        if material_gain(board.fen(), [move.uci(), *reply[:LINE_PLIES]]) > 0:
            return True
    return False


def _pinned(board: chess.Board, pinner: chess.Square, pinned: chess.Square, behind: Any) -> bool:
    """With the pinned piece gone, the pinner attacks a more valuable piece of the same side."""
    a, b = board.piece_at(pinner), board.piece_at(pinned)
    if a is None or b is None or a.color == b.color:
        return False
    if pinned not in board.attacks(pinner):
        return False
    gone = board.copy(stack=False)
    gone.remove_piece_at(pinned)
    targets = [_square(behind)] if behind is not None else list(gone.attacks(pinner))
    for target in targets:
        c = gone.piece_at(target)
        line = chess.SquareSet(chess.between(pinner, target))
        if (
            c is not None
            and c.color == b.color
            and pinned in line
            and target in gone.attacks(pinner)
            and _VALUES[c.piece_type] > _VALUES[b.piece_type]
        ):
            return True
    return False


_SLIDING = (chess.BISHOP, chess.ROOK, chess.QUEEN)


def _squares(value: Any, least: int) -> list[chess.Square]:
    if not isinstance(value, list) or len(value) < least:
        raise _Malformed
    return [_square(v) for v in value]


def _forks(b: chess.Board, square: chess.Square, targets: list[chess.Square]) -> bool:
    piece = b.piece_at(square)
    return piece is not None and all(
        (t_piece := b.piece_at(t)) is not None
        and t_piece.color != piece.color
        and t in b.attacks(square)
        for t in targets
    )


def _skewers(b: chess.Board, slider: chess.Square, front: chess.Square, behind: Any) -> bool:
    s, f = b.piece_at(slider), b.piece_at(front)
    if s is None or f is None or s.color == f.color or front not in b.attacks(slider):
        return False
    gone = b.copy(stack=False)
    gone.remove_piece_at(front)
    back = gone.piece_at(_square(behind))
    return (
        back is not None
        and back.color == f.color
        and _square(behind) in gone.attacks(slider)
        and _square(behind) in chess.SquareSet(chess.ray(slider, front))
        and _VALUES[f.piece_type] >= _VALUES[back.piece_type]
    )


def _battery(b: chess.Board, a: chess.Square, c: chess.Square) -> bool:
    x, y = b.piece_at(a), b.piece_at(c)
    return (
        x is not None
        and y is not None
        and x.color == y.color
        and x.piece_type in _SLIDING
        and y.piece_type in _SLIDING
        and c in b.attacks(a)
        and a in b.attacks(c)
    )


def _only_defender(b: chess.Board, defender: chess.Square, target: chess.Square) -> bool:
    piece = b.piece_at(target)
    if piece is None or not b.attackers(not piece.color, target):
        return False
    able = [
        d
        for d in b.attackers(piece.color, target)
        if not b.is_pinned(piece.color, d) or target in b.pin(piece.color, d)
    ]
    return able == [defender]


def _blocks(fen: str, played: chess.Move, f: Mapping[str, Any]) -> Verdict:
    slider, target = _square(f["slider"]), _square(f["target"])
    named = _named_move(fen, played, f.get("move"))
    if named is None:
        return "incorrect"
    board, move = named
    after = board.copy(stack=False)
    after.push(move)
    return _verdict(
        board.color_at(slider) == (not board.turn)
        and board.color_at(target) == board.turn
        and target in board.attacks(slider)
        and target not in after.attacks(slider)
        and after.piece_at(target) is not None
    )


def _check_map(claim: Claim, fen: str, played: chess.Move) -> Verdict:
    """The relation-map claims (G2a1), checked with python-chess attacks only."""
    f, kind = claim.fields, claim.type
    boards = _boards(fen, played, f.get("when"))
    if kind == "blocks":
        if "slider" not in f or "target" not in f:
            raise _Malformed
        return _blocks(fen, played, f)
    if kind == "fork":
        square, targets = _square(f.get("square")), _squares(f.get("targets"), 1)
        return _verdict(len(targets) >= 2 and any(_forks(b, square, targets) for b in boards))
    if kind == "skewer":
        if "front" not in f or "behind" not in f:
            raise _Malformed
        slider, front = _square(f.get("slider")), _square(f["front"])
        return _verdict(any(_skewers(b, slider, front, f["behind"]) for b in boards))
    if kind == "battery":
        a, c = _squares(f.get("pieces"), 2)[:2]
        return _verdict(any(_battery(b, a, c) for b in boards))
    if kind == "sole_defender":
        if "defender" not in f:
            raise _Malformed
        defender, target = _square(f["defender"]), _square(f.get("target"))
        return _verdict(any(_only_defender(b, defender, target) for b in boards))
    square, targets = _square(f.get("square")), _squares(f.get("targets"), 1)
    return _verdict(
        len(targets) >= 2
        and any(all(_only_defender(b, square, t) for t in targets) for b in boards)
    )


def _outcome(tablebase: Tablebase | None, board: chess.Board, color: chess.Color) -> Outcome:
    """The tablebase outcome for `color`. Malformed when the tablebase does not know it."""
    found = probe(tablebase, board)
    if found is None:
        raise _Malformed
    return found if board.turn == color else flip(found)


def _check_exact(claim: Claim, fen: str, played: chess.Move, tablebase: Tablebase) -> Verdict:
    """An eval claim the tablebase decides (G2b)."""
    f = claim.fields
    board = _boards(fen, played, "after")[0]
    result = _outcome(tablebase, board, _color(f.get("color")))
    claimed = f.get("win_chance")
    if claimed is not None:
        if not isinstance(claimed, int | float) or isinstance(claimed, bool):
            raise _Malformed
        if result == "win":
            return _verdict(claimed >= TABLEBASE_WIN)
        if result == "loss":
            return _verdict(claimed <= TABLEBASE_LOSS)
        return _verdict(abs(claimed - 50) <= TABLEBASE_DRAW_SLACK)
    state = _TABLEBASE_STATES.get(str(f.get("state", "")).lower())
    if state is None:
        raise _Malformed
    return _verdict(state == result)


def _check_result(
    claim: Claim, fen: str, played: chess.Move, tablebase: Tablebase | None
) -> Verdict:
    """A claim that the move changes the endgame result with best play (G2b)."""
    f = claim.fields
    color = _color(f.get("color"))
    said = (str(f.get("from", "")).lower(), str(f.get("to", "")).lower())
    if any(x not in ("win", "draw", "loss") for x in said):
        raise _Malformed
    board = chess.Board(fen)
    before = _outcome(tablebase, board, color)
    now = _outcome(tablebase, _boards(fen, played, "after")[0], color)
    return _verdict(said == (before, now))


def _check(
    claim: Claim, fen: str, played: chess.Move, oracle: Oracle, tablebase: Tablebase | None
) -> Verdict:
    f = claim.fields
    kind = claim.type
    if kind == "result":
        return _check_result(claim, fen, played, tablebase)
    if kind == "eval" and probe(tablebase, _boards(fen, played, "after")[0]) is not None:
        assert tablebase is not None
        return _check_exact(claim, fen, played, tablebase)
    if kind == "missed":
        # The named move is good, the played one is not, and the reason holds for the named one.
        start, better = chess.Board(fen), chess.Move.from_uci(str(f["move"]))
        if better not in start.legal_moves or _drop(oracle, start, better) >= INACCURACY_DROP:
            return "incorrect"
        if _drop(oracle, start, played) < INACCURACY_DROP:
            return "incorrect"
        inner = {k: v for k, v in f["claim"].items() if k != "type"}
        return _check(Claim(1, f["claim"]["type"], inner), fen, better, oracle, tablebase)
    if kind in REASON_TYPES:
        return _check_reason(claim, fen, played, oracle)
    if kind in ("fork", "skewer", "battery", "sole_defender", "overloaded", "blocks"):
        return _check_map(claim, fen, played)
    if kind == "pin":
        if "pinner" not in f or "pinned" not in f:
            raise _Malformed
        pinner, pinned = _square(f["pinner"]), _square(f["pinned"])
        return _verdict(
            any(
                _pinned(b, pinner, pinned, f.get("behind"))
                for b in _boards(fen, played, f.get("when"))
            )
        )
    if kind == "discovered":
        if "slider" not in f or "target" not in f:
            raise _Malformed
        slider, target = _square(f["slider"]), _square(f["target"])
        named = _named_move(fen, played, f.get("move"))
        if named is None:
            return "incorrect"
        board, move = named
        after = board.copy(stack=False)
        after.push(move)
        own, enemy = after.piece_at(slider), after.piece_at(target)
        return _verdict(
            own is not None
            and enemy is not None
            and own.color == board.turn
            and enemy.color != board.turn
            and slider != move.to_square
            and target in after.attacks(slider)
            and target not in board.attacks(slider)
        )
    if kind in ("piece_on", "attacks", "hanging"):
        if "square" not in f:
            raise _Malformed
        square = _square(f["square"])
        boards = _boards(fen, played, f.get("when"))
        if kind == "piece_on":
            want = chess.PIECE_NAMES.index(str(f.get("piece", "")).lower())
            if want <= 0:
                raise _Malformed
            color = _color(f["color"]) if "color" in f else None
            return _verdict(
                any(
                    (p := b.piece_at(square)) is not None
                    and p.piece_type == want
                    and (color is None or p.color == color)
                    for b in boards
                )
            )
        if kind == "attacks":
            target = _square(f.get("target"))
            return _verdict(any(b.piece_at(square) and target in b.attacks(square) for b in boards))
        return _verdict(any(_wins_piece(b, square, oracle) for b in boards))
    if kind in ("check", "capture", "best_move", "move_quality"):
        named = _named_move(fen, played, f.get("move"))
        if named is None:
            return "incorrect"
        board, move = named
        if kind == "check":
            return _verdict(board.gives_check(move))
        if kind == "capture":
            if not board.is_capture(move):
                return "incorrect"
            if "piece" not in f:
                return "correct"
            taken = chess.PAWN if board.is_en_passant(move) else board.piece_type_at(move.to_square)
            return _verdict(chess.piece_name(taken or chess.PAWN) == str(f["piece"]).lower())
        drop = _drop(oracle, board, move)
        if kind == "best_move":
            if not isinstance(f.get("is_best", True), bool):
                raise _Malformed
            return _verdict((drop < BEST_DROP) == f.get("is_best", True))
        checks = []
        if "quality" in f:
            bounds = _QUALITY_RANGES.get(str(f["quality"]).lower())
            if bounds is None:
                raise _Malformed
            low, high = bounds
            bound = f.get("quality_bound")
            if bound not in (None, "at least", "at worst"):
                raise _Malformed
            above = bound == "at worst" or low - QUALITY_SLACK <= drop
            below = bound == "at least" or drop < high + QUALITY_SLACK
            checks.append(above and below)
        if "cost" in f:
            cost = f["cost"]
            if not isinstance(cost, int | float) or isinstance(cost, bool):
                raise _Malformed
            if f.get("cost_bound") not in (None, "at least"):
                raise _Malformed
            floor = f.get("cost_bound") == "at least"
            off = max(drop, 0.0) - float(cost)
            checks.append(off >= 0 if floor else abs(off) <= COST_SLACK)
        if not checks:
            raise _Malformed
        return _verdict(all(checks))
    if kind == "mate_in":
        color, n = _color(f.get("color")), f.get("n")
        if not isinstance(n, int) or n < 1:
            raise _Malformed
        for board in _boards(fen, played, None):
            value, _ = evaluate(oracle, board.fen())
            if isinstance(value, Mate) and _mate_winner(value, board) == color:
                moves = abs(value.mate)
                if moves <= n:
                    return "correct"
        return "incorrect"
    if kind == "eval":
        color = _color(f.get("color"))
        state = str(f.get("state", "")).lower()
        board = _boards(fen, played, "after")[0]
        value, _ = evaluate(oracle, board.fen())
        chance = win_chance(value, "white" if board.turn else "black")
        chance = chance if color == chess.WHITE else 100 - chance
        claimed = f.get("win_chance")
        if claimed is not None:
            if not isinstance(claimed, int | float) or isinstance(claimed, bool):
                raise _Malformed
            return _verdict(abs(chance - float(claimed)) <= WIN_CHANCE_SLACK)
        if state in ("better", "winning", "advantage"):
            return _verdict(chance > BETTER)
        if state in ("worse", "losing", "disadvantage"):
            return _verdict(chance < WORSE)
        if state in ("equal", "balanced", "drawn", "draw"):
            return _verdict(40 <= chance <= 60)
        raise _Malformed
    if kind == "line":
        return _check_line(f.get("moves"), fen, played, oracle)
    if kind == "material":
        color = _color(f.get("color"))
        change = str(f.get("change", "wins")).lower()
        if change not in ("wins", "loses"):
            raise _Malformed
        _, reply = evaluate(oracle, _boards(fen, played, "after")[0].fen())
        line = settled_line(fen, [played.uci(), *reply], LASTING_PLIES)
        if line is None:
            return "unverifiable"
        gain = material_gain(fen, line)
        if color != chess.Board(fen).turn:
            gain = -gain
        if change == "loses":
            gain = -gain
        amount = f.get("amount")
        if amount is not None and not isinstance(amount, int | float):
            raise _Malformed
        return _verdict(gain > 0 and (amount is None or abs(gain - abs(amount)) <= 1))
    if kind == "theme":
        theme = _THEME_NAMES.get(re.sub(r"[^a-z0-9]", "", str(f.get("name", "")).lower()))
        if theme is None:
            return "unverifiable"
        board = chess.Board(fen)
        _, reply = evaluate(oracle, _boards(fen, played, "after")[0].fen())
        _, best = evaluate(oracle, fen)
        found: set[str] = set()
        for line in ([played.uci(), *reply[:LINE_PLIES]], best[: LINE_PLIES + 1]):
            try:
                found |= tag_line(board, line)
            except ValueError:
                continue
        return _verdict(theme in found)
    return "unverifiable"


def _line_from(
    start: chess.Board, moves: Sequence[Any], played: chess.Move | None, oracle: Oracle
) -> bool:
    """True when the moves are legal from `start` and each loses under 5 points.

    `played` is exempt when it opens the line: the claim is about what follows it.
    """
    board = start.copy(stack=False)
    for i, san in enumerate(moves[:MAX_LINE_PLIES]):
        try:
            move = board.parse_san(clean_san(san))
        except ValueError:
            return False
        exempt = i == 0 and move == played
        if not exempt and _drop(oracle, board, move) >= INACCURACY_DROP:
            return False
        board.push(move)
    return True


def _check_line(moves: Any, fen: str, played: chess.Move, oracle: Oracle) -> Verdict:
    """A line may start before or after the played move. Correct when either reading holds."""
    if not isinstance(moves, list) or not moves:
        raise _Malformed
    before = chess.Board(fen)
    after = before.copy(stack=False)
    after.push(played)
    return _verdict(
        _line_from(before, moves, played, oracle) or _line_from(after, moves, None, oracle)
    )


def verify(
    claim: Claim, fen: str, move_uci: str, oracle: Oracle, tablebase: Tablebase | None = None
) -> Verdict:
    """Check one claim about a move.

    Args:
        claim: The typed claim.
        fen: The position before the move.
        move_uci: The played move.
        oracle: The verifier engine. It should search deeper than the facts engine.
        tablebase: Exact outcomes for 7 pieces or fewer. It decides eval claims there, and
            result claims need it.

    Returns:
        The verdict.
    """
    if claim.type not in CLAIM_TYPES:
        return "unverifiable"
    try:
        return _check(claim, fen, chess.Move.from_uci(move_uci), oracle, tablebase)
    except (_Malformed, KeyError, TypeError, ValueError):
        return "unverifiable"


def verify_all(
    claims: Sequence[Claim],
    fen: str,
    move_uci: str,
    oracle: Oracle,
    tablebase: Tablebase | None = None,
) -> list[Verdict]:
    """Check every claim of one answer."""
    return [verify(c, fen, move_uci, oracle, tablebase) for c in claims]
