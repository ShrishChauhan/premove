"""The coach gateway: engine facts, LLM phrasing, the claim check and the template fallback.

`explain` runs in this order: facts, cache read, budget check, provider call, claim check,
cache write, budget charge. It never raises for LLM or store trouble. Every failure path
returns the template text with a `reason`.

The prompt and the claim check come from `premove_chess.coach_check`, the code the coach eval
scored. The prompt holds only the move and the facts, never a user id or name.
"""

import hashlib
import json
import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, NamedTuple, Protocol
from uuid import UUID

import chess
import httpx
from pydantic import TypeAdapter, ValidationError

from premove.coach.facts import build_facts
from premove.coach.provider import ProviderError, chat
from premove.coach.schemas import CoachFact, CoachSentence, ExplainAnswer, ExplainRequest
from premove.settings import Settings
from premove_chess.coach_check import GROUNDED_PROMPT, claim_check, split_sentences
from premove_chess.coach_facts import Fact

logger = logging.getLogger(__name__)

CHECK_VERSION = 1
"""The claim check's version in the cache key.

Bump it whenever `premove_chess.coach_check.claim_check` changes. A cached answer holds only
the sentences that passed the old check, so a new check must not read it.
"""
QUESTION = "explain_move"
"""The question type in the cache key. Position chat adds more."""
TOKEN_RESERVE = 2_000
"""A call starts only when today's tokens plus this reserve stay under the daily limit."""

_CITE = re.compile(r"\[(F\d+(?:\s*,\s*F\d+)*)\]")
_SENTENCES = TypeAdapter(list[CoachSentence])


class StoreError(Exception):
    """The store could not answer. Budget reads fail closed. Cache reads count as a miss."""


class Usage(NamedTuple):
    """Today's live answers for one user, and today's tokens and requests for all users."""

    user_answers: int
    tokens: int
    requests: int


class CoachStore(Protocol):
    """The cache of checked answers and the daily budget counters.

    Each method raises `StoreError` when the store fails.
    """

    async def get_answer(self, key: str) -> str | None:
        """The cached value, or None on a miss."""
        ...

    async def put_answer(self, key: str, value: str) -> None:
        """Caches the value."""
        ...

    async def usage(self, user_id: UUID) -> Usage:
        """Today's counters."""
        ...

    async def charge(self, user_id: UUID | None, tokens: int) -> None:
        """Counts one live call and its tokens for the day.

        It also counts one answer for `user_id`. None counts only the day.
        """
        ...


@dataclass(frozen=True)
class CoachDeps:
    """What `explain` needs besides the request."""

    settings: Settings
    client: httpx.AsyncClient
    store: CoachStore


def cache_key(model: str, request: ExplainRequest, found: Sequence[Fact]) -> str:
    """The cache key. It holds the facts, so false engine output reaches only its own entry."""
    parts = [GROUNDED_PROMPT, str(CHECK_VERSION), model, QUESTION, request.fen, request.move_uci]
    parts += [f.text for f in found]
    digest = hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()
    return f"coach:v1:{digest}"


def _prompt(request: ExplainRequest, found: Sequence[Fact]) -> str:
    """The eval's grounded prompt, filled as `premove_ml.coach_eval` fills it."""
    board = chess.Board(request.fen)
    side = "White" if board.turn == chess.WHITE else "Black"
    san = board.san(chess.Move.from_uci(request.move_uci))
    listing = "\n".join(f"{f.id}: {f.text}" for f in found)
    return GROUNDED_PROMPT.format(side=side, san=san, facts=listing)


def _checked(text: str, found: Sequence[Fact]) -> list[CoachSentence]:
    """The sentences that pass the claim check, each with its cited fact ids."""
    result = claim_check(text, found)
    raw = split_sentences(text)
    out = []
    for i in result.kept:
        ids = [x.strip() for m in _CITE.finditer(raw[i]) for x in m.group(1).split(",")]
        out.append(CoachSentence(text=result.sentences[i], fact_ids=ids))
    return out


def _answer(
    found: Sequence[Fact],
    sentences: list[CoachSentence],
    source: Literal["llm", "cache"],
) -> ExplainAnswer:
    """The checked sentences, or the template when the check dropped every sentence."""
    if not sentences:
        return _template(found, "check")
    return ExplainAnswer(sentences=sentences, facts=_facts(found), source=source)


def _facts(found: Sequence[Fact]) -> list[CoachFact]:
    return [CoachFact(id=f.id, kind=f.kind, text=f.text) for f in found]


def _template(
    found: Sequence[Fact], reason: Literal["off", "budget", "provider", "check"]
) -> ExplainAnswer:
    """The template answer: every fact as its own sentence, citing itself."""
    return ExplainAnswer(
        sentences=[CoachSentence(text=f.text, fact_ids=[f.id]) for f in found],
        facts=_facts(found),
        source="template",
        reason=reason,
    )


async def _cached(store: CoachStore, key: str) -> list[CoachSentence] | None:
    try:
        value = await store.get_answer(key)
    except StoreError:
        logger.warning("Coach cache read failed. Counting it as a miss.")
        return None
    if value is None:
        return None
    try:
        return _SENTENCES.validate_json(value)
    except ValidationError:
        logger.warning("Coach cache entry unreadable. Counting it as a miss.")
        return None


def _within_budget(usage: Usage, settings: Settings) -> bool:
    return (
        usage.user_answers < settings.coach_user_daily_answers
        and usage.requests < settings.coach_daily_requests
        and usage.tokens + TOKEN_RESERVE < settings.coach_daily_tokens
    )


async def explain(request: ExplainRequest, user_id: UUID, deps: CoachDeps) -> ExplainAnswer:
    """The coach's answer for one move.

    The budget read and the charge are two store calls, so parallel requests can pass a
    limit by a few calls. The token reserve covers that.

    Raises:
        InvalidRequest: The FEN, the move or a pv is not legal.
    """
    found = build_facts(request)
    settings, store = deps.settings, deps.store
    if not settings.coach_llm_enabled:
        return _template(found, "off")

    key = cache_key(settings.coach_llm_model, request, found)
    hit = await _cached(store, key)
    if hit is not None:
        return _answer(found, hit, "cache")

    try:
        usage = await store.usage(user_id)
    except StoreError:
        logger.warning("Coach budget read failed. Answering with the template.")
        return _template(found, "budget")
    if not _within_budget(usage, settings):
        return _template(found, "budget")

    try:
        reply = await chat(deps.client, settings, _prompt(request, found))
    except ProviderError as err:
        logger.warning("%s Answering with the template.", err)
        # The user got no answer, so only the day's request count grows.
        await _charge(store, None, 0)
        return _template(found, "provider")

    sentences = _checked(reply.text, found)
    try:
        await store.put_answer(key, _SENTENCES.dump_json(sentences).decode())
    except StoreError:
        logger.warning("Coach cache write failed.")
    await _charge(store, user_id, reply.tokens)
    return _answer(found, sentences, "llm")


async def _charge(store: CoachStore, user_id: UUID | None, tokens: int) -> None:
    try:
        await store.charge(user_id, tokens)
    except StoreError:
        logger.warning("Coach budget charge failed.")
