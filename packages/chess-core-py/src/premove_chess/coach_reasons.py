"""Positional reasons for the coach: guards, trades, open files, follow-ups and more (c16g).

Each detector passed a test on study moves of authors kept back for it. The reasons state board
facts, or facts the engine confirms at every depth. Only good moves get them: `coach_plan` drops
every fact that does not speak against a mistake or blunder.
"""

from collections.abc import Callable, Sequence

import chess

from premove_chess.avoided_trades import avoided_trade
from premove_chess.centre_push import centre_push, stopped_push
from premove_chess.coach_facts import Item, Oracle, _shared
from premove_chess.coach_why import _chance, _known
from premove_chess.concepts import rooks_on_open_files
from premove_chess.doubled_pawns import accepts_doubled, inflicts_doubled
from premove_chess.good_squares import (
    centre_pawn,
    gains_space,
    knight_outpost,
    regroups,
    rook_on_seventh,
    rook_to_half_open,
    stands,
)
from premove_chess.guards import guarded, proven
from premove_chess.king_cover import loosens_cover
from premove_chess.line_effects import file_opened_for_rook
from premove_chess.next_idea import Search, next_idea
from premove_chess.next_purpose import clause, next_purpose
from premove_chess.pawn_ideas import advances_passer, contacts, new_passers
from premove_chess.pawn_support import (
    opened_diagonals,
    pressed_pawns,
    supported_pawns,
    supported_pieces,
)
from premove_chess.poison import pinned_taker, poisoned
from premove_chess.relations import pins, win
from premove_chess.stops import denied, stopped
from premove_chess.trades import TRADE_VALUES, Trade, pair_change, trades

NEW_KINDS = (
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
"""Fact kinds of this module, in the order the coach states them.

On draft accounts an author names the idea on 30% of the guards, 45% of the trades, 16% of the
bishop pair facts and 10% of the open files."""


class _Unknown(Exception):
    """The oracle does not hold a position. No fact follows from it."""


def _on(board: chess.Board, square: chess.Square) -> str:
    piece = board.piece_type_at(square)
    return f"{chess.piece_name(piece or chess.PAWN)} on {chess.square_name(square)}"


def _proven(
    board: chess.Board, move: chess.Move, square: chess.Square, oracles: Sequence[Oracle]
) -> bool:
    def confirms(oracle: Oracle) -> bool:
        def chance(position: chess.Board) -> float:
            if position.is_checkmate():
                return 0.0 if position.turn != board.turn else 100.0
            known = _known(oracle, position.fen())
            if known is None:
                raise _Unknown
            return _chance(known[0], position, not board.turn)

        try:
            return proven(board, move, square, chance)
        except _Unknown:
            return False

    return bool(oracles) and all(confirms(o) for o in oracles)


def _guards(
    board: chess.Board, move: chess.Move, san: str, side: str, oracles: Sequence[Oracle]
) -> list[Item]:
    to = chess.square_name(move.to_square)
    return [
        (
            "guards",
            f"{san} defends {side}'s {_on(board, s)}.",
            {"type": "defends", "square": to, "target": chess.square_name(s), "when": "after"},
        )
        for s in guarded(board, move)
        if _proven(board, move, s, oracles)
    ]


def _pawn_support(
    board: chess.Board,
    move: chess.Move,
    san: str,
    side: str,
    other: str,
    oracles: Sequence[Oracle],
) -> list[Item]:
    """A needed guard of a pawn or piece, a new attacker of a weak pawn, an opened diagonal.

    The moved man must not be taken in the first plies of any line.
    """
    found = [
        ("support", f"{san} defends {side}'s pawn on {chess.square_name(s)}.", s)
        for s in supported_pawns(board, move)
        if not _proven(board, move, s, oracles)
    ]
    found += [
        ("support_piece", f"{san} defends {side}'s {_on(board, s)}.", s)
        for s in supported_pieces(board, move)
        if not _proven(board, move, s, oracles)
    ]
    found += [
        ("press", f"{san} puts pressure on {other}'s pawn on {chess.square_name(s)}.", s)
        for s in pressed_pawns(board, move)
    ]
    after = _pushed(board, move)
    found += [
        ("diagonal", f"{san} opens the diagonal of {side}'s {_on(after, s)}.", s)
        for s in opened_diagonals(board, move)
    ]
    if not found:
        return []
    known = [_known(o, after.fen()) for o in oracles]
    if not stands(move.to_square, [k[1] if k else [] for k in known]):
        return []
    return [
        (kind, text, {"type": "purpose", "purpose": kind, "target": chess.square_name(s)})
        for kind, text, s in found
    ]


def _trade_text(trade: Trade, san: str, side: str, other: str) -> str:
    ours, theirs = chess.piece_name(trade.ours), chess.piece_name(trade.theirs)
    if trade.kind == "takes":
        return f"{san} trades {side}'s {ours} for {other}'s {theirs}."
    if trade.kind == "offers":
        return f"{san} offers to trade {side}'s {ours} for {other}'s {theirs}."
    where = chess.square_name(trade.square)
    return f"After {san}, {side} can trade {ours}s on {where}."


def _trades(board: chess.Board, move: chess.Move, san: str, side: str, other: str) -> list[Item]:
    """The trade of the most valuable men. One is enough for a sentence."""
    found = trades(board, move)
    if not found:
        return []
    best = max(found, key=lambda t: TRADE_VALUES[t.ours])
    claim = {"type": "purpose", "purpose": "trades"}
    return [("trade", _trade_text(best, san, side, other), claim)]


def _pair(board: chess.Board, move: chess.Move, san: str, side: str, other: str) -> list[Item]:
    text = {
        "takes_their_pair": f"{san} takes one of {other}'s two bishops. {side} keeps both.",
        "gives_our_pair": f"{san} gives up one of {side}'s two bishops for a knight.",
        "only_we_have_pair": f"After {san}, only {side} has two bishops.",
        None: "",
    }[pair_change(board, move)]
    return [("bishop_pair", text, {"type": "purpose", "purpose": "bishop_pair"})] if text else []


def _open_file(board: chess.Board, move: chess.Move, san: str, side: str) -> list[Item]:
    """A quiet rook move to an open file it was not on."""
    start, to = move.from_square, move.to_square
    if board.is_capture(move) or chess.square_file(start) == chess.square_file(to):
        return []
    if board.piece_type_at(start) != chess.ROOK or board.is_check():
        return []
    after = board.copy(stack=False)
    after.push(move)
    if not any(r.square == to and r.open for r in rooks_on_open_files(after)):
        return []
    name = chess.FILE_NAMES[chess.square_file(to)]
    text = f"{san} puts {side}'s rook on the open {name}-file."
    return [("open_file", text, {"type": "purpose", "purpose": "open_file"})]


def _pushed(board: chess.Board, move: chess.Move) -> chess.Board:
    after = board.copy(stack=False)
    after.push(move)
    return after


def _search(
    oracle: Oracle, color: chess.Color
) -> Callable[[chess.Board], tuple[float, Sequence[str]]]:
    """One engine depth as win chance for `color` and the line. Raises when it has no answer."""

    def run(position: chess.Board) -> tuple[float, Sequence[str]]:
        known = _known(oracle, position.fen())
        if known is None:
            raise _Unknown
        return _chance(known[0], position, color), known[1]

    return run


def _stops(
    board: chess.Board, move: chess.Move, san: str, other: str, oracles: Sequence[Oracle]
) -> list[Item]:
    try:
        searches = [_search(o, board.turn) for o in oracles]
        wish = (
            stopped(board, move, searches)
            or denied(board, move, searches)
            or stopped_push(board, move, searches)
        )
    except _Unknown:
        return []
    if wish is None:
        return []
    text = f"{san} stops {other}'s {wish}, which would now lose material."
    return [("stops", text, {"type": "purpose", "purpose": "stops", "wish": wish})]


def _centre_push(
    board: chess.Board, move: chess.Move, san: str, oracles: Sequence[Oracle]
) -> list[Item]:
    try:
        push = centre_push(board, move, [_search(o, board.turn) for o in oracles])
    except _Unknown:
        return []
    if push is None:
        return []
    text = f"{san} prepares {push}, which would have lost material before."
    return [("push", text, {"type": "purpose", "purpose": "prepares_push", "push": push})]


def _poison(
    board: chess.Board,
    move: chess.Move,
    san: str,
    side: str,
    other: str,
    oracles: Sequence[Oracle],
) -> list[Item]:
    """The captures that fail, most costly first. One is enough for a sentence."""
    after = _pushed(board, move)
    pinned = pinned_taker(board, move)
    if pinned:
        text = f"After {san}, {other}'s {_on(after, pinned[0])} is pinned and cannot take on "
        to = chess.square_name(move.to_square)
        claim = {"type": "purpose", "purpose": "pinned_taker"}
        return [("poison", f"{text}{to}.", claim | {"target": chess.square_name(pinned[0])})]
    try:
        found = poisoned(board, move, [_search(o, board.turn) for o in oracles])
    except _Unknown:
        return []
    if not found:
        return []
    best = max(found, key=lambda p: p.gain)
    take, answer = after.san(best.capture), _pushed(after, best.capture).san(best.answer)
    text = f"After {san}, {other} cannot safely play {take}, because {side} answers {answer}."
    return [("poison", text, {"type": "purpose", "purpose": "poison", "capture": take})]


def _castles(board: chess.Board, move: chess.Move, san: str, side: str) -> list[Item]:
    if not board.is_castling(move):
        return []
    king = chess.square_name(move.to_square)
    file = 5 if chess.square_file(move.to_square) == 6 else 3
    rook = chess.square_name(chess.square(file, chess.square_rank(move.to_square)))
    text = f"{san} castles: {side}'s king goes to {king} and the rook to {rook}."
    return [("castles", text, {"type": "purpose", "purpose": "castles"})]


def _shields(board: chess.Board, square: chess.Square) -> bool:
    """Whether moving the man off its line would cost its side the king or material behind it.

    That holds for the king, a man worth more than the slider, and a man nobody guards.
    """
    color = board.color_at(square)
    for slider in board.attackers(not color, square):
        if board.piece_type_at(slider) not in (chess.BISHOP, chess.ROOK, chess.QUEEN):
            continue
        beyond = chess.SquareSet(chess.ray(slider, square)) & board.occupied_co[bool(color)]
        for behind in beyond:
            line = chess.SquareSet(chess.between(slider, behind)) & board.occupied
            if line != chess.SquareSet([square]):
                continue
            kind = board.piece_type_at(behind)
            worth, taker = _worth(board, behind), _worth(board, slider)
            if kind == chess.KING or worth > taker or not board.attackers(bool(color), behind):
                return True
    return False


def _worth(board: chess.Board, square: chess.Square) -> int:
    return TRADE_VALUES.get(board.piece_type_at(square) or chess.PAWN, 100)


def _unpins(board: chess.Board, move: chess.Move, san: str, side: str) -> list[Item]:
    """Own men that were pinned and are free after a quiet move of another man."""
    if board.is_capture(move):
        return []
    after = _pushed(board, move)
    before = {p.pinned for p in pins(board) if p.color == board.turn} - {move.from_square}
    free = {s for s in before if _shields(board, s) and not _shields(after, s)}
    return [
        (
            "unpins",
            f"After {san}, {side}'s {_on(after, s)} is no longer pinned.",
            {"type": "purpose", "purpose": "unpins", "target": chess.square_name(s)},
        )
        for s in sorted(free)
    ]


def _passer(
    board: chess.Board, move: chess.Move, san: str, side: str, oracles: Sequence[Oracle]
) -> list[Item]:
    """A passed pawn that the move makes or pushes. The most advanced one is enough."""
    if advances_passer(board, move):
        text = f"{san} pushes {side}'s passed pawn to {chess.square_name(move.to_square)}."
        return [("passer", text, {"type": "purpose", "purpose": "pushes_passer"})]
    after = _pushed(board, move)
    known = [_known(o, after.fen()) for o in oracles]
    found = new_passers(board, move, [k[1] if k else [] for k in known])
    if not found:
        return []
    ahead = max if board.turn == chess.WHITE else min
    square = chess.square_name(ahead(found, key=chess.square_rank))
    text = f"After {san}, {side} has a new passed pawn on {square}."
    return [("passer", text, {"type": "purpose", "purpose": "passer", "target": square})]


def _lever(board: chess.Board, move: chess.Move, san: str, other: str) -> list[Item]:
    found = contacts(board, move)
    if not found:
        return []
    square = chess.square_name(found[0])
    text = f"{san} attacks {other}'s pawn on {square} with a pawn."
    return [("lever", text, {"type": "purpose", "purpose": "lever", "target": square})]


def _squares(
    board: chess.Board, move: chess.Move, san: str, side: str, other: str, oracles: Sequence[Oracle]
) -> list[Item]:
    """Outpost, seventh rank, half-open file and space. The man must stand in every line."""
    to = chess.square_name(move.to_square)
    rules = (
        ("outpost", knight_outpost, f"No pawn of {other} can attack {side}'s knight on {to}."),
        ("seventh", rook_on_seventh, f"{san} puts {side}'s rook on the seventh rank."),
        (
            "half_open",
            rook_to_half_open,
            f"{san} puts {side}'s rook on the half-open {to[0]}-file.",
        ),
        ("space", gains_space, f"{san} gains space for {side} {_WINGS[to[0]]}."),
    )
    centre = centre_pawn(board, move)
    found = [
        (kind, text)
        for kind, rule, text in rules
        if rule(board, move) and not (kind == "space" and centre)
    ]
    if centre:
        names = [chess.square_name(s) for s in centre]
        taken = names[0] == to
        covers = " and ".join(names[1:] if taken else names)
        does = [f"takes {to}"] * taken + [f"covers {covers}"] * bool(covers)
        found.append(("centre", f"{san} fights for the centre: the pawn {' and '.join(does)}."))
    if not found:
        return []
    known = [_known(o, _pushed(board, move).fen()) for o in oracles]
    if not stands(move.to_square, [k[1] if k else [] for k in known]):
        return []
    return [(kind, text, {"type": "purpose", "purpose": kind}) for kind, text in found]


_WINGS = {
    **dict.fromkeys("abc", "on the queenside"),
    **dict.fromkeys("de", "in the centre"),
    **dict.fromkeys("fgh", "on the kingside"),
}


def _exits(board: chess.Board, color: chess.Color) -> set[chess.Square]:
    """Free squares off the back rank that the king can step to, with no enemy guard."""
    king = board.king(color)
    if king is None or chess.square_rank(king) != (0 if color else 7):
        return set()
    return {
        s
        for s in board.attacks(king)
        if chess.square_rank(s) != chess.square_rank(king)
        and not board.piece_at(s)
        and not board.is_attacked_by(not color, s)
    }


def _luft(board: chess.Board, move: chess.Move, san: str, side: str) -> list[Item]:
    """A pawn move that gives a king shut in on its back rank its first way out."""
    us, king = board.turn, board.king(board.turn)
    quiet_pawn = board.piece_type_at(move.from_square) == chess.PAWN and not board.is_capture(move)
    heavy = board.pieces(chess.ROOK, not us) | board.pieces(chess.QUEEN, not us)
    if king is None or not quiet_pawn or not heavy or board.is_check():
        return []
    if chess.square_file(king) in (3, 4) or chess.square_rank(king) != (0 if us else 7):
        return []
    found = _exits(_pushed(board, move), us)
    if _exits(board, us) or not found:
        return []
    out = chess.square_name(min(found))
    text = f"{san} gives {side}'s king on {chess.square_name(king)} a way out on {out}."
    return [("luft", text, {"type": "purpose", "purpose": "luft", "square": out})]


def _pawn_guards(board: chess.Board, color: chess.Color) -> chess.SquareSet:
    out = chess.SquareSet()
    for pawn in board.pieces(chess.PAWN, color):
        out |= board.attacks(pawn)
    return out


def _cover(board: chess.Board, move: chess.Move, san: str, side: str) -> list[Item]:
    """What a pawn move in front of the own king costs: squares that no pawn guards any more."""
    us, king = board.turn, board.king(board.turn)
    if king is None or not loosens_cover(board, move):
        return []
    gone = _pawn_guards(board, us) - _pawn_guards(_pushed(board, move), us)
    lost = [chess.square_name(s) for s in gone if chess.square_distance(s, king) <= 2]
    if not lost:
        return []
    text = f"The cost of {san}: no pawn guards {' or '.join(lost)} near {side}'s king any more."
    return [("cover", text, {"type": "purpose", "purpose": "cover", "squares": lost})]


def _tempo(
    board: chess.Board, move: chess.Move, san: str, other: str, oracles: Sequence[Oracle]
) -> list[Item]:
    """A quiet move hits a better piece, which is lost if it stays, and the reply moves it."""
    if board.is_capture(move) or board.gives_check(move) or not oracles:
        return []
    after = _pushed(board, move)
    lines = [known[1][:1] if (known := _known(o, after.fen())) else [] for o in oracles]
    replies = _shared(lines[0], lines[-1])
    if not replies:
        return []
    reply = chess.Move.from_uci(replies[0])
    hit = reply.from_square
    piece, mover = after.piece_type_at(hit), board.piece_type_at(move.from_square)
    if piece in (None, chess.PAWN, chess.KING) or mover is None or after.is_capture(reply):
        return []
    if TRADE_VALUES[piece or chess.PAWN] <= TRADE_VALUES[mover]:
        return []
    if hit not in after.attacks(move.to_square) or (not board.is_check() and win(board, hit) > 0):
        return []
    if win(_pushed(after, chess.Move.null()), hit) <= 0:
        return []
    text = f"{san} attacks {other}'s {_on(after, hit)}, which has to move."
    claim = {"type": "purpose", "purpose": "tempo", "target": chess.square_name(hit)}
    return [("tempo", text, claim)]


def _next(
    board: chess.Board, move: chess.Move, san: str, side: str, oracles: Sequence[Oracle]
) -> list[Item]:
    def search(oracle: Oracle) -> Search:
        def run(position: chess.Board) -> tuple[float, chess.Move | None]:
            known = _known(oracle, position.fen())
            if known is None:
                raise _Unknown
            value, line = known
            best = chess.Move.from_uci(line[0]) if line else None
            return _chance(value, position, board.turn), best

        return run

    try:
        idea = next_idea(board, move, [search(o) for o in oracles])
    except _Unknown:
        return []
    if idea is None:
        return []
    claim = {"type": "purpose", "purpose": "next", "follow": idea.san}
    text = f"After {san}, {side} can follow up with {idea.san}"
    why = next_purpose(board, move, idea.move)
    if why is not None:
        claim["why"] = why
        text += f", {clause(_pushed(board, move), idea.move, why)}"
    return [("next", f"{text}.", claim)]


def _avoids_trade(
    board: chess.Board, move: chess.Move, san: str, side: str, other: str
) -> list[Item]:
    found = avoided_trade(board, move)
    if found is None:
        return []
    ours, theirs = (chess.piece_name(board.piece_type_at(s) or chess.PAWN) for s in found)
    if ours == theirs:
        text = f"{san} avoids a trade of {ours}s."
    else:
        text = f"{san} avoids a trade of {side}'s {ours} for {other}'s {theirs}."
    claim = {"type": "purpose", "purpose": "avoids_trade", "target": chess.square_name(found[1])}
    return [("avoids_trade", text, claim)]


def _opens_file(
    board: chess.Board, move: chess.Move, san: str, side: str, oracles: Sequence[Oracle]
) -> list[Item]:
    """A file the move opens at once, when a rook uses it in the line of every depth.

    The rook only picks the moves worth a word. The text states the board, because 7 of 70 claims
    that the file opens for the rook failed a deeper search (c22).
    """
    after = _pushed(board, move)
    known = [_known(o, after.fen()) for o in oracles]
    found = {file_opened_for_rook(board, move, k[1]) if k else None for k in known}
    if len(found) != 1 or (opened := found.pop()) is None or not opened[1]:
        return []
    file = chess.FILE_NAMES[opened[0]]
    text = f"{san} opens the {file}-file for {side}: no {side.lower()} pawn is left on it."
    return [("opens_file", text, {"type": "purpose", "purpose": "opens_file", "file": file})]


def _regroups(board: chess.Board, move: chess.Move, san: str, side: str) -> list[Item]:
    if not regroups(board, move):
        return []
    piece = chess.piece_name(board.piece_type_at(move.from_square) or chess.PAWN)
    start, to = chess.square_name(move.from_square), chess.square_name(move.to_square)
    text = f"{san} reroutes {side}'s {piece} from {start} to {to}."
    return [("regroups", text, {"type": "purpose", "purpose": "regroups"})]


def _doubles(board: chess.Board, move: chess.Move, san: str, other: str) -> list[Item]:
    pair = inflicts_doubled(board, move)
    if not pair:
        return []
    file = chess.FILE_NAMES[chess.square_file(pair[0])]
    text = f"If a pawn takes back after {san}, {other} has doubled pawns on the {file}-file."
    return [("doubles", text, {"type": "purpose", "purpose": "doubles", "file": file})]


def _own_doubled(board: chess.Board, move: chess.Move, san: str, side: str) -> list[Item]:
    pair = accepts_doubled(board, move)
    if not pair:
        return []
    file = chess.FILE_NAMES[chess.square_file(pair[0])]
    text = f"The cost of {san}: {side} has doubled pawns on the {file}-file."
    return [("own_doubled", text, {"type": "purpose", "purpose": "own_doubled", "file": file})]


def positional_reasons(
    board: chess.Board, move: chess.Move, san: str, oracles: Sequence[Oracle], alone: bool
) -> list[Item]:
    """The reasons of `NEW_KINDS` for a move, in that order.

    Args:
        board: The position before the move.
        move: A legal move of the side to move.
        san: The move in SAN.
        oracles: The engine at each depth. A position one of them does not hold gives no fact.
        alone: No sharper reason was found. Then a loosened king cover is not stated by itself.

    The follow-up is stated beside any other reason (c20). Held back, it named the planned move of
    the author on 5 of 20 draft moves, although its step was right on 10. A move that
    gains time is the exception: the man it hits moves away.
    """
    side, other = ("White", "Black") if board.turn == chess.WHITE else ("Black", "White")
    out = _poison(board, move, san, side, other, oracles)
    out += _castles(board, move, san, side)
    out += _guards(board, move, san, side, oracles)
    out += _pawn_support(board, move, san, side, other, oracles)
    out += _stops(board, move, san, other, oracles)
    out += _centre_push(board, move, san, oracles)
    out += _tempo(board, move, san, other, oracles)
    out += _trades(board, move, san, side, other)
    out += _avoids_trade(board, move, san, side, other)
    out += _unpins(board, move, san, side)
    out += _passer(board, move, san, side, oracles)
    out += _lever(board, move, san, other)
    out += _luft(board, move, san, side)
    out += _pair(board, move, san, side, other)
    out += _open_file(board, move, san, side)
    out += _squares(board, move, san, side, other, oracles)
    out += _opens_file(board, move, san, side, oracles)
    out += _regroups(board, move, san, side)
    out += _doubles(board, move, san, other)
    if not any(item[0] == "tempo" for item in out):  # The follow-up takes a man that will move.
        pushes = [item[2].get("push") for item in out if len(item) == 3 and item[0] == "push"]
        follow = _next(board, move, san, side, oracles)
        out += [i for i in follow if len(i) < 3 or i[2].get("follow") not in pushes]
    if out or not alone:  # A cost is never the only thing said for a good move.
        out += _cover(board, move, san, side)
        out += _own_doubled(board, move, san, side)
    return out
