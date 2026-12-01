"""The grounded coach prompt and the claim check, shared by the API and the coach eval.

The LLM gets only the engine facts (`coach_facts`) and must cite them. The claim check keeps a
sentence only when its citations support it. When every sentence drops, the template text
replaces the answer.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from premove_chess.coach_facts import Fact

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

    A sentence drops when it cites no fact or an unknown id, or when it names a square or a
    SAN move that its cited facts do not hold. When every sentence drops, the template text
    replaces the answer (`fallback`).
    """
    by_id = {f.id: f.text for f in found}
    raw = split_sentences(text)
    kept = []
    for i, sentence in enumerate(raw):
        ids = [x.strip() for m in _CITE.finditer(sentence) for x in m.group(1).split(",")]
        if not ids or any(x not in by_id for x in ids):
            continue
        cited = " ".join(by_id[x] for x in ids)
        body = _strip(sentence)
        tokens = _SAN.findall(body) + _SQUARE.findall(_SAN.sub(" ", body))
        if all(t.rstrip("+#") in cited for t in tokens):
            kept.append(i)
    return CheckResult([_strip(s) for s in raw], kept, not kept)
