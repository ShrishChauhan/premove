"""The answer plan and sentence check v3 (G2d, design sections 3.4 to 3.6, G2f3).

Code decides what to say: the move, its grade, then the facts with the most win chance at
stake, until they hold 80% of the largest stake, at most 4 besides the move. The LLM only
phrases that plan, one sentence per item, as JSON. The check keeps a sentence only when its
cited plan facts hold every square, move, number, quality word and polarity word in it. A
reason word needs a cited certified fact (`Fact.because`, G2e1). Check v3 (G2f3) also needs the
facts to name each idea, outcome and piece, and a cause to join two facts. A failed or missing
item gets its template sentence, so every plan fact is said.

A mistake or blunder gets only the reasons against it. "b5 attacks the knight" is true of a
blunder too, but it reads as praise.

Held kinds (`HELD_KINDS`) never reach the plan: `facts` drops them. That agreement gate is the
light calibration. Full conformal calibration comes with G2f.
"""

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import chess

from premove_chess.coach_check import supported
from premove_chess.coach_facts import Fact, stake

SLOT_KINDS = ("move", "quality", "best")
"""What the question is about: the played move, its grade and the best move."""
CONTEXT_KINDS = ("eval", "line", "quiet")
"""What an unclear plan says instead of reasons."""
MAX_ITEMS = 4
"""Plan items besides the move fact."""
SHARE = 0.8
"""Reasons are added until they hold this share of the largest stake."""
PURPOSE_IMPACT = 2.0
"""A develop, castle, connect or battery fact: positional, so a small fixed stake."""
PURPOSE_IMPACTS = {
    "poison": 10.0,
    "pinned_taker": 10.0,
    "tempo": 3.0,
    "stops": 2.9,
    "develops": 2.5,
    "centre": 2.45,
    "push": 2.44,
    "trades": 2.4,
    "avoids_trade": 2.38,
    "support": 2.37,
    "support_piece": 2.36,
    "castles": 2.35,
    "unpins": 2.3,
    "opens_file": 2.25,
    "next": 2.2,
    "regroups": 2.05,
    "prepares_castling": 2.1,
    "luft": 2.0,
    "passer": 1.95,
    "bishop_pair": 1.9,
    "lever": 1.85,
    "press": 1.82,
    "diagonal": 1.81,
    "open_file": 1.8,
    "space": 1.79,
    "half_open": 1.78,
    "pushes_passer": 1.75,
    "seventh": 1.74,
    "outpost": 1.73,
    "connects_rooks": 1.7,
    "doubles": 1.65,
    "cover": 1.6,
    "own_doubled": 1.55,
}
"""The order of positional reasons (c16g): how often study authors name the idea when its
detector fires, on draft accounts. A trained ranker did not beat this fixed order. The places
of `poison`, `next`, `tempo`, `stops`, `unpins` and `luft` are choices, not measurements."""
BATTERY_IMPACT = 1.5
LOOSE_KINDS = ("attacks", "sole_defender", "overloaded")
"""Relations that win nothing by themselves. Without a certificate (`Fact.because`) they count
as a small positional reason (c16g): study authors named 4% of the attacks, and the full stake
of the target pushed out trades, which they named 40% of the time."""
CHECK_IMPACT = 5.0
KING_PAWNS = 9.0
"""A king named as a target counts as a queen."""
_STAKE_FIELDS = {
    "fork": ("targets",),
    "skewer": ("front",),
    "pin": ("pinned",),
    "discovered": ("target",),
    "overloaded": ("targets",),
    "sole_defender": ("target",),
    "attacks": ("target",),
    "blocks": ("target",),
    "hanging": ("square",),
    "defends": ("target",),
}
_PAWNS = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}

PLAN_PROMPT = """You are a chess coach. Explain {side}'s move {san} to a club player.
Write one short sentence for each fact below, in the same order. A sentence may join two facts.
Say only what the facts state. Add no square, piece, move, number or quality word they do not hold.
Name no idea or outcome the facts do not name, such as a fork, pin, threat, mate or win.
Name each piece only as the facts do.
Use "because", "so that" or "leads to" only to join a fact marked (reason) to another fact.
Answer with JSON only, like this: {{"sentences": [{{"text": "White plays Nd4.", "facts": ["F1"]}}]}}

Facts:
{facts}"""

_POLARITY = re.compile(
    r"\b(wins?|winning|won|lose|loses|losing|lost|loss|cannot|can't|can|before|after)\b",
    re.IGNORECASE,
)
_POLES = {"won": "win", "winning": "win", "wins": "win", "lose": "loss", "loses": "loss"}
_POLES |= {"losing": "loss", "lost": "loss", "can't": "cannot"}
_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$")
_IDEAS = {
    "fork": r"forks?|forking|forked",
    "pin": r"pins?|pinned|pinning",
    "skewer": r"skewer\w*",
    "discover": r"discover\w*",
    "overload": r"overload\w*",
    "defend": r"defend\w*|defen[cs]es?|protect\w*",
    "battery": r"battery|batteries",
    "attack": r"attack\w*",
    "threat": r"threat\w*",
    "hang": r"hang\w*|loose|undefended",
    "trap": r"trap\w*",
    "sacrifice": r"sacrific\w*",
    "deflect": r"deflect\w*|decoy\w*",
    "mate": r"mat(?:e|es|ed|ing)|mateIn\d",
    "check": r"checks?|checking",
    "develop": r"develop\w*",
    "castle": r"castl\w*",
    "connect": r"connect\w*",
    "block": r"block\w*",
    "promote": r"promot\w*",
    "material": r"material",
    "advantage": r"advantage\w*",
    "equal": r"equal\w*",
    "draw": r"draws?|drawn|drawing",
    "decisive": r"decisive\w*",
    "refute": r"refut\w*",
    "stop": r"stops?|stopp\w*|prevent\w*",
}
"""Idea and outcome words by stem (G2f3). A sentence names one only when its facts do."""
_IDEA = re.compile(
    r"\b(?:" + "|".join(f"(?P<{k}>{v})" for k, v in _IDEAS.items()) + r")\b", re.IGNORECASE
)
_CHECKMATE = re.compile(r"\bcheckmate[sd]?\b", re.IGNORECASE)
_PIECE = re.compile(r"\b(pawn|knight|bishop|rook|queen|king)s?\b", re.IGNORECASE)
_SAN_PIECE = re.compile(r"\b([KQRBN])[a-h1-8x]*[a-h][1-8]")
_LETTERS = {"K": "king", "Q": "queen", "R": "rook", "B": "bishop", "N": "knight"}
_PAWN_MOVE = re.compile(r"(?<!on )(?<!to )(?<!from )\b[a-h](?:x[a-h])?[1-8]\b")
_CAUSE = re.compile(
    r"\b(because|so that|leads? to|in order to|thanks to|therefore|as a result)\b", re.IGNORECASE
)


@dataclass(frozen=True)
class Plan:
    """The facts to say, in order. Unclear when no reason passed: eval and line only."""

    facts: list[Fact]
    unclear: bool


@dataclass(frozen=True)
class PlanSentence:
    """One answer sentence and the plan facts it says."""

    text: str
    fact_ids: list[str]


@dataclass(frozen=True)
class PlanAnswer:
    """Checked sentences in plan order, and how many plan items got their template."""

    sentences: list[PlanSentence]
    templated: int
    items: int


def impact(fact: Fact, after: chess.Board, probes: Mapping[str, float] | None = None) -> float:
    """Win-chance points at stake in one fact.

    Engine facts carry their own (`Fact.impact`). A relation fact holds the most valuable
    piece its claim names, as win chance, or its probe effect or threat gain when larger.
    """
    if fact.kind == "check":
        return CHECK_IMPACT
    claim = fact.claim or {}
    if fact.kind == "missed":
        return fact.impact
    fields = _STAKE_FIELDS.get(str(claim.get("type")))
    if fields is None:
        if claim.get("type") == "battery":
            return BATTERY_IMPACT
        fixed = PURPOSE_IMPACTS.get(str(claim.get("purpose")), PURPOSE_IMPACT)
        return fixed if claim else fact.impact
    if fact.kind in LOOSE_KINDS and not fact.because:
        return PURPOSE_IMPACT
    names: list[str] = []
    for f in fields:
        value = claim.get(f)
        names += list(value) if isinstance(value, list) else [str(value)]
    best = 0.0
    for name in names:
        piece = after.piece_at(chess.parse_square(name))
        pawns = KING_PAWNS if piece and piece.piece_type == chess.KING else 0.0
        if piece and piece.piece_type != chess.KING:
            pawns = _PAWNS[piece.piece_type]
        best = max(best, stake(pawns), (probes or {}).get(name, 0.0))
    return max(best, fact.impact)


def answer_plan(
    found: Sequence[Fact], after: chess.Board, probes: Mapping[str, float] | None = None
) -> Plan:
    """The facts to say: the slot, then reasons by impact (design section 3.4).

    After a mistake or blunder, only facts against the move are reasons. With none, the plan is
    unclear and says the eval and the engine line.
    """
    slot = [f for f in found if f.kind in SLOT_KINDS]
    bad = any(f.kind == "quality" and f.against for f in found)
    scored = [(impact(f, after, probes), f) for f in found if f.against or not bad]
    reasons = sorted(
        ((s, f) for s, f in scored if f.kind not in (*SLOT_KINDS, *CONTEXT_KINDS) and s > 0),
        key=lambda x: -x[0],
    )
    target = SHARE * max((s for s, _ in scored), default=0.0)
    room = MAX_ITEMS - sum(f.kind != "move" for f in slot)
    chosen: list[Fact] = []
    held = 0.0
    for score, fact in reasons:
        if held >= target or len(chosen) >= room:
            break
        chosen.append(fact)
        held += score
    if chosen:
        return Plan([*slot, *chosen], unclear=False)
    return Plan([*slot, *(f for f in found if f.kind in CONTEXT_KINDS)], unclear=True)


def plan_listing(plan: Plan) -> str:
    """The plan's facts for the prompt, one per line. Certified reasons carry "(reason)"."""
    return "\n".join(f"{f.id}{' (reason)' if f.because else ''}: {f.text}" for f in plan.facts)


def _poles(text: str) -> set[str]:
    return {_POLES.get(w.lower(), w.lower()) for w in _POLARITY.findall(text)}


def _ideas(text: str) -> set[str]:
    """Idea and outcome stems. "+" names a check and "#" a mate."""
    found = {m.lastgroup or "" for m in _IDEA.finditer(_CHECKMATE.sub("check mate", text))}
    return (
        found
        | ({"check"} if "+" in text else set())
        | ({"check", "mate"} if "#" in text else set())
    )


def _pieces(text: str, facts: bool = False) -> set[str]:
    """Piece names. In facts, a SAN move also names its piece, and a pawn move a pawn."""
    found = {m.lower() for m in _PIECE.findall(text)}
    if facts:
        found |= {_LETTERS[x] for x in _SAN_PIECE.findall(text)}
        found |= {"pawn"} if _PAWN_MOVE.search(text) else set()
    return found


def _strict(text: str, ids: Sequence[str], cited: str, reasons: set[str]) -> bool:
    """The v3 rules (G2f3): no new idea, outcome or piece, and a cause joins two facts."""
    if not _ideas(text) <= _ideas(cited) or not _pieces(text) <= _pieces(cited, facts=True):
        return False
    return not (_CAUSE.search(text) and (len(set(ids)) < 2 or not reasons & set(ids)))


def plan_check(reply: str, plan: Plan) -> PlanAnswer:
    """Sentence check v3 over a JSON reply. Recall is 100%: missing items get templates."""
    by_id = {f.id: f.text for f in plan.facts}
    kinds = {f.id: f.kind for f in plan.facts}
    order = {f.id: i for i, f in enumerate(plan.facts)}
    reasons = {f.id for f in plan.facts if f.because}
    try:
        rows = json.loads(_FENCE.sub("", reply.strip()))["sentences"]
        pairs = [(str(r["text"]).strip(), [str(x) for x in r["facts"]]) for r in rows]
    except (ValueError, KeyError, TypeError):
        pairs = []
    kept: list[PlanSentence] = []
    said: set[str] = set()
    for text, ids in pairs:
        ok = supported(text, ids, by_id, kinds, reasons)
        cited = " ".join(by_id[x] for x in ids) if ok else ""
        ok = ok and _poles(text) <= _poles(cited) and _strict(text, ids, cited, reasons)
        if ok and not said & set(ids):
            kept.append(PlanSentence(text, ids))
            said |= set(ids)
    missing = [f for f in plan.facts if f.id not in said]
    kept += [PlanSentence(f.text, [f.id]) for f in missing]
    kept.sort(key=lambda s: min(order[x] for x in s.fact_ids))
    return PlanAnswer(kept, templated=len(missing), items=len(plan.facts))
