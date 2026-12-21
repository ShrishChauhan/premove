"""After a mistake or blunder: the strongest thing the engine's best move would have done (c18).

The facts of the best move come from `coach_facts.facts`, so every reason passed the same checks
as a reason for a played move.
"""

from collections.abc import Collection

import chess

from premove_chess.coach_facts import REASON_KINDS, Fact, Item, Oracle, facts
from premove_chess.tablebase import Tablebase

LEFT_OUT = frozenset({"next", "cover", "battery"})
"""Kinds too weak to explain what a bad move missed."""
MIN_SHARE = 0.5
"""The share of the bad move's cost a reason must hold. On study moves a smaller reason was true
but beside the point: "h4 gains space" does not explain a lost piece."""


def _told(fact: Fact, best: str, side: str) -> tuple[str, dict[str, object]] | None:
    """The fact as a sentence that stands alone, with its claim."""
    if fact.claim is not None and fact.kind in (*REASON_KINDS, "threat", "prevents"):
        return fact.text, dict(fact.claim)
    if fact.kind == "mate" and fact.impact:
        if "mates in" in fact.text:
            n = int(fact.text.rstrip(".").rsplit(" ", 1)[1])
            return f"{best} forces mate.", {"type": "mate_in", "color": side, "n": n}
        return fact.text, {"type": "mate_in", "color": side, "n": 1}
    if fact.kind == "material":
        claim: dict[str, object] = {"type": "material", "color": side, "change": "wins"}
        return f"{best} wins material in the engine line.", claim
    return None


def missed_chance(
    fen: str,
    best: chess.Move,
    said: Collection[str],
    cost: float,
    oracle: Oracle,
    deep: Oracle | None = None,
    tablebase: Tablebase | None = None,
) -> tuple[Item, float] | None:
    """The strongest reason for the best move, and its impact.

    Args:
        fen: The position before the bad move.
        best: The move both depths call best.
        said: Fact kinds that hold for the played move too. It missed none of those.
        cost: Win chance points the bad move costs.
        oracle: The engine.
        deep: The deeper engine.
        tablebase: Exact outcomes.

    Returns:
        None when no reason is left, or when the oracle does not hold the positions it needs.
    """
    from premove_chess.coach_plan import impact

    board = chess.Board(fen)
    san, side = board.san(best), "white" if board.turn == chess.WHITE else "black"
    try:
        found = facts(fen, best.uci(), oracle, deep=deep, tablebase=tablebase, missed=False)
    except KeyError:
        return None
    if not any(f.kind == "quality" and " good move" in f.text for f in found):
        return None
    after = board.copy(stack=False)
    after.push(best)
    ranked = []
    for fact in found:
        if fact.against or fact.kind in said or fact.kind in LEFT_OUT:
            continue
        told = _told(fact, san, side)
        if told is not None:
            ranked.append((impact(fact, after), *told))
    if not ranked:
        return None
    score, text, claim = max(ranked, key=lambda r: r[0])
    if score < MIN_SHARE * cost:
        return None
    item = (
        "missed",
        f"The better move was {san}. {text}",
        {"type": "missed", "move": best.uci(), "claim": claim},
    )
    return item, score
