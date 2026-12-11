"""The grounded coach prompt and the claim check, shared by the API and the coach eval.

The LLM gets only the engine facts (`coach_facts`) and must cite them. The claim check keeps a
sentence only when its citations support it. When every sentence drops, the template text
replaces the answer.
"""

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

from premove_chess.coach_facts import REASON_KINDS, Fact

GROUNDED_PROMPT = """You are a chess coach. Explain {side}'s move {san} to a club player in 2 to 4 short sentences.
Use only the facts below. Add no chess claim that the facts do not state.
If a fact says the position is quiet, say you are not sure there is a tactic.
End every sentence with the ids of the facts it uses, in brackets, like this: White wins a knight [F2, F5].

Facts:
{facts}"""

_CITE = re.compile(r"\s*\[(F\d+(?:\s*,\s*F\d+)*)\]")
_SQUARE = re.compile(r"\b[a-h][1-8]\b")
_SAN = re.compile(
    r"\b(?:[KQRBN][a-h]?[1-8]?x?[a-h][1-8]|[a-h]x[a-h][1-8](?:=[QRBN])?)[+#]?|O-O(?:-O)?"
)


_NUMBER = re.compile(r"(\d+(?:\.\d+)?)\s*(%|percent|points?|pawns?)(?!\w)", re.IGNORECASE)
_QUALITY = re.compile(
    r"\b(best|good|inaccura(?:cy|cies|te)|mistakes?|blunder(?:s|ed)?)\b", re.IGNORECASE
)
_REASON = re.compile(r"\b(because|so that)\b", re.IGNORECASE)
"""Reason words. Not "which": on validation it opened only plain relative clauses."""
REASON_FACTS = (*REASON_KINDS, "hanging", "material", "mate", "theme")
"""Fact kinds that support a reason word."""


def _numbers(text: str) -> set[tuple[float, str]]:
    """Each number with its unit: %, point or pawn."""
    out = set()
    for m in _NUMBER.finditer(text):
        unit = m.group(2).lower()
        out.add((float(m.group(1)), "%" if unit in ("%", "percent") else unit.rstrip("s")))
    return out


def _qualities(text: str) -> set[str]:
    """Quality words, as best, good, inaccuracy, mistake or blunder."""
    stems = {"inaccura": "inaccuracy", "mistake": "mistake", "blunder": "blunder"}
    out = set()
    for word in _QUALITY.findall(text):
        word = word.lower()
        out.add(next((v for k, v in stems.items() if word.startswith(k)), word))
    return out


@dataclass(frozen=True)
class CheckResult:
    """The claim check result: sentences without citations, the kept indices, and the fallback flag."""

    sentences: list[str]
    kept: list[int]
    fallback: bool


def split_sentences(text: str) -> list[str]:
    """Sentences of an answer. A citation after the period moves in front of it."""
    text = re.sub(r"\*{2,}|_{2,}|`|^\s*(?:#+|[-*])\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"([.!?])\s*(\[F\d+(?:\s*,\s*F\d+)*\])", r" \2\1", text.strip())
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])", text)
    return [re.sub(r"\s+", " ", p).strip() for p in parts if p.strip()]


def _strip(sentence: str) -> str:
    return re.sub(r"\s+([.!?])", r"\1", _CITE.sub("", sentence)).strip()


def claim_check(text: str, found: Sequence[Fact]) -> CheckResult:
    """The product's claim check. Keeps a sentence only when its citations support it.

    A sentence drops when it cites no fact or an unknown id. It also drops when it names
    something its cited facts do not hold: a square, a SAN move, a number of percent, points
    or pawns, or a quality word (best, good, inaccuracy, mistake, blunder). A reason word
    (because, so that) needs a cited fact of a `REASON_FACTS` kind. When every
    sentence drops, the template text replaces the answer (`fallback`).
    """
    by_id = {f.id: f.text for f in found}
    kinds = {f.id: f.kind for f in found}
    raw = split_sentences(text)
    kept = []
    for i, sentence in enumerate(raw):
        ids = [x.strip() for m in _CITE.finditer(sentence) for x in m.group(1).split(",")]
        if supported(_strip(sentence), ids, by_id, kinds):
            kept.append(i)
    return CheckResult([_strip(s) for s in raw], kept, not kept)


def supported(
    body: str,
    ids: Sequence[str],
    by_id: Mapping[str, str],
    kinds: Mapping[str, str],
    reasons: Collection[str] | None = None,
) -> bool:
    """True when the cited facts hold everything the sentence names (the v1 rules).

    It needs at least one known id. Every square and SAN move, every number of percent,
    points or pawns, and every quality word must appear in the cited facts. A reason word
    needs a cited fact of a `REASON_FACTS` kind, or one of the `reasons` ids when given.
    """
    if not ids or any(x not in by_id for x in ids):
        return False
    cited = " ".join(by_id[x] for x in ids)
    tokens = _SAN.findall(body) + _SQUARE.findall(_SAN.sub(" ", body))
    if not all(t.rstrip("+#") in cited for t in tokens):
        return False
    if not _numbers(body) <= _numbers(cited) or not _qualities(body) <= _qualities(cited):
        return False
    if reasons is None:
        reasons = [x for x in ids if kinds[x] in REASON_FACTS]
    return not (_REASON.search(body) and not any(x in reasons for x in ids))
