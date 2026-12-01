import json
import logging
from collections.abc import Callable
from uuid import UUID

import httpx
import pytest
from conftest import make_test_settings

from premove.coach import gateway
from premove.coach.facts import build_facts
from premove.coach.gateway import (
    TOKEN_RESERVE,
    CoachDeps,
    StoreError,
    Usage,
    cache_key,
    explain,
)
from premove.coach.provider import USER_AGENT
from premove.coach.schemas import ExplainRequest
from premove.settings import PLACEHOLDER, Settings
from premove_chess.coach_check import GROUNDED_PROMPT

pytestmark = pytest.mark.anyio

USER = UUID("00000000-0000-0000-0000-000000000001")
KEY = "test-key-not-real-123456"
MODEL = "qwen/test-model"
REQUEST = ExplainRequest.model_validate(
    {
        "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "move_uci": "g1f3",
        "before": {"cp": 30, "pv": ["g1f3", "d7d5"]},
        "after": {"cp": 25, "pv": ["d7d5", "d2d4"]},
    }
)
FACTS = build_facts(REQUEST)
GOOD = "White plays Nf3 [F1]. It develops a knight [F1]."
BAD = "White plays Nf3 [F1]. The knight eyes e5 and wins 3 pawns [F1]."


def coach_settings(**update: object) -> Settings:
    return make_test_settings().model_copy(
        update={
            "coach_llm_base_url": "https://llm.test/v1/",
            "coach_llm_api_key": KEY,
            "coach_llm_model": MODEL,
            "coach_user_daily_answers": 2,
            "coach_daily_tokens": 10_000,
            "coach_daily_requests": 5,
            **update,
        }
    )


class FakeStore:
    """A `CoachStore` in dicts. `fail` makes the named method raise `StoreError`."""

    def __init__(self, fail: frozenset[str] = frozenset()) -> None:
        self.fail = fail
        self.cache: dict[str, str] = {}
        self.user_answers: dict[UUID, int] = {}
        self.tokens = self.requests = 0
        self.charges: list[tuple[UUID | None, int]] = []

    def _check(self, name: str) -> None:
        if name in self.fail:
            raise StoreError("valkey down")

    async def get_answer(self, key: str) -> str | None:
        self._check("get_answer")
        return self.cache.get(key)

    async def put_answer(self, key: str, value: str) -> None:
        self._check("put_answer")
        self.cache[key] = value

    async def usage(self, user_id: UUID) -> Usage:
        self._check("usage")
        return Usage(self.user_answers.get(user_id, 0), self.tokens, self.requests)

    async def charge(self, user_id: UUID | None, tokens: int) -> None:
        self._check("charge")
        self.charges.append((user_id, tokens))
        if user_id is not None:
            self.user_answers[user_id] = self.user_answers.get(user_id, 0) + 1
        self.tokens += tokens
        self.requests += 1


def llm_reply(
    text: str, tokens: int = 321, headers: dict[str, str] | None = None
) -> httpx.Response:
    body = {"choices": [{"message": {"content": text}}], "usage": {"total_tokens": tokens}}
    return httpx.Response(200, json=body, headers=headers or {})


class FakeLlm:
    """An httpx transport handler that records requests and returns canned responses."""

    def __init__(self, respond: Callable[[httpx.Request], httpx.Response]) -> None:
        self.respond = respond
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.respond(request)


def deps(
    llm: FakeLlm, store: FakeStore | None = None, settings: Settings | None = None
) -> CoachDeps:
    client = httpx.AsyncClient(transport=httpx.MockTransport(llm))
    return CoachDeps(settings or coach_settings(), client, store or FakeStore())


async def test_llm_off_gives_template_with_no_call() -> None:
    llm, store = FakeLlm(lambda _: llm_reply(GOOD)), FakeStore()
    answer = await explain(
        REQUEST, USER, deps(llm, store, coach_settings(coach_llm_api_key=PLACEHOLDER))
    )
    assert (answer.source, answer.reason) == ("template", "off")
    assert [s.text for s in answer.sentences] == [f.text for f in FACTS]
    assert [s.fact_ids for s in answer.sentences] == [[f.id] for f in FACTS]
    assert not llm.requests and not store.charges


async def test_placeholder_model_turns_the_llm_off() -> None:
    assert not coach_settings(coach_llm_model=PLACEHOLDER).coach_llm_enabled
    assert coach_settings().coach_llm_enabled


async def test_checked_answer_is_returned_cached_and_charged() -> None:
    llm, store = FakeLlm(lambda _: llm_reply(GOOD, tokens=321)), FakeStore()
    answer = await explain(REQUEST, USER, deps(llm, store))
    assert (answer.source, answer.reason) == ("llm", None)
    assert [(s.text, s.fact_ids) for s in answer.sentences] == [
        ("White plays Nf3.", ["F1"]),
        ("It develops a knight.", ["F1"]),
    ]
    assert [f.id for f in answer.facts] == [f.id for f in FACTS]
    assert store.charges == [(USER, 321)]
    assert list(store.cache) == [cache_key(MODEL, REQUEST, FACTS)]


async def test_request_body_matches_the_eval() -> None:
    llm = FakeLlm(lambda _: llm_reply(GOOD))
    await explain(REQUEST, USER, deps(llm))
    sent = llm.requests[0]
    assert str(sent.url) == "https://llm.test/v1/chat/completions"
    assert sent.headers["user-agent"] == USER_AGENT
    assert sent.headers["authorization"] == f"Bearer {KEY}"
    body = json.loads(sent.content)
    listing = "\n".join(f"{f.id}: {f.text}" for f in FACTS)
    prompt = GROUNDED_PROMPT.format(side="White", san="Nf3", facts=listing)
    assert body["messages"] == [{"role": "user", "content": prompt}]
    assert (body["model"], body["temperature"], body["reasoning_effort"]) == (MODEL, 0.0, "none")
    assert str(USER) not in sent.content.decode()


async def test_failing_sentence_is_dropped() -> None:
    llm = FakeLlm(lambda _: llm_reply(BAD))
    answer = await explain(REQUEST, USER, deps(llm))
    assert answer.source == "llm"
    assert [s.text for s in answer.sentences] == ["White plays Nf3."]


async def test_all_sentences_failing_gives_template_check() -> None:
    llm, store = FakeLlm(lambda _: llm_reply("The knight eyes e5 [F1].", tokens=50)), FakeStore()
    answer = await explain(REQUEST, USER, deps(llm, store))
    assert (answer.source, answer.reason) == ("template", "check")
    assert [s.text for s in answer.sentences] == [f.text for f in FACTS]
    assert store.charges == [(USER, 50)]
    # A repeat reads the cache: no second call, and the answer stays the template.
    again = await explain(REQUEST, USER, deps(llm, store))
    assert (again.source, again.reason) == ("template", "check")
    assert len(llm.requests) == 1


@pytest.mark.parametrize("status", [429, 500, 401])
async def test_provider_error_gives_template_provider(status: int) -> None:
    llm, store = FakeLlm(lambda _: httpx.Response(status, text=f"bad {KEY}")), FakeStore()
    answer = await explain(REQUEST, USER, deps(llm, store))
    assert (answer.source, answer.reason) == ("template", "provider")
    assert len(llm.requests) == 1  # no retry
    # A failed call counts against the day's requests, never the user's answers.
    assert store.charges == [(None, 0)]
    assert (store.requests, store.user_answers) == (1, {})
    assert not store.cache


async def test_provider_timeout_gives_template_provider() -> None:
    def hang(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    answer = await explain(REQUEST, USER, deps(FakeLlm(hang)))
    assert (answer.source, answer.reason) == ("template", "provider")


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, text="not json"),
        httpx.Response(200, json={"choices": []}),
        httpx.Response(200, json={"choices": [{"message": {"content": None}}]}),
    ],
)
async def test_unreadable_reply_gives_template_provider(response: httpx.Response) -> None:
    answer = await explain(REQUEST, USER, deps(FakeLlm(lambda _: response)))
    assert (answer.source, answer.reason) == ("template", "provider")


async def test_provider_error_log_holds_no_key(caplog: pytest.LogCaptureFixture) -> None:
    llm = FakeLlm(lambda _: httpx.Response(403, text=f"key {KEY} rejected"))
    with caplog.at_level(logging.WARNING):
        await explain(REQUEST, USER, deps(llm))
    assert "403" in caplog.text
    assert KEY not in caplog.text


async def test_low_rate_limit_logs_a_warning(caplog: pytest.LogCaptureFixture) -> None:
    headers = {"x-ratelimit-limit-tokens": "200000", "x-ratelimit-remaining-tokens": "15000"}
    llm = FakeLlm(lambda _: llm_reply(GOOD, headers=headers))
    with caplog.at_level(logging.WARNING):
        answer = await explain(REQUEST, USER, deps(llm))
    assert answer.source == "llm"
    assert "tokens" in caplog.text


async def test_cache_hit_makes_no_call_and_charges_nothing() -> None:
    store = FakeStore()
    await explain(REQUEST, USER, deps(FakeLlm(lambda _: llm_reply(GOOD)), store))
    llm = FakeLlm(lambda _: llm_reply(GOOD))
    answer = await explain(REQUEST, USER, deps(llm, store))
    assert (answer.source, answer.reason) == ("cache", None)
    assert [s.text for s in answer.sentences] == ["White plays Nf3.", "It develops a knight."]
    assert not llm.requests
    assert len(store.charges) == 1


async def test_cache_key_holds_the_facts() -> None:
    other = REQUEST.model_copy(update={"after": REQUEST.after.model_copy(update={"cp": -400})})
    assert cache_key(MODEL, REQUEST, FACTS) != cache_key(MODEL, other, build_facts(other))
    assert cache_key(MODEL, REQUEST, FACTS) != cache_key("other/model", REQUEST, FACTS)
    assert cache_key(MODEL, REQUEST, FACTS).startswith("coach:v1:")


async def test_cache_key_holds_the_check_version(monkeypatch: pytest.MonkeyPatch) -> None:
    old = cache_key(MODEL, REQUEST, FACTS)
    monkeypatch.setattr(gateway, "CHECK_VERSION", gateway.CHECK_VERSION + 1)
    assert cache_key(MODEL, REQUEST, FACTS) != old


async def test_unreadable_cache_entry_is_a_miss() -> None:
    store = FakeStore()
    store.cache[cache_key(MODEL, REQUEST, FACTS)] = "{not json"
    llm = FakeLlm(lambda _: llm_reply(GOOD))
    answer = await explain(REQUEST, USER, deps(llm, store))
    assert answer.source == "llm"
    assert len(llm.requests) == 1


async def test_cache_errors_count_as_a_miss() -> None:
    store = FakeStore(fail=frozenset({"get_answer", "put_answer"}))
    llm = FakeLlm(lambda _: llm_reply(GOOD))
    answer = await explain(REQUEST, USER, deps(llm, store))
    assert answer.source == "llm"
    assert store.charges == [(USER, 321)]


async def test_user_budget_spent_gives_template_budget() -> None:
    store = FakeStore()
    store.user_answers[USER] = 2
    llm = FakeLlm(lambda _: llm_reply(GOOD))
    answer = await explain(REQUEST, USER, deps(llm, store))
    assert (answer.source, answer.reason) == ("template", "budget")
    assert not llm.requests and not store.charges


async def test_global_token_limit_gives_template_budget() -> None:
    store = FakeStore()
    store.tokens = 10_000 - TOKEN_RESERVE
    llm = FakeLlm(lambda _: llm_reply(GOOD))
    answer = await explain(REQUEST, USER, deps(llm, store))
    assert (answer.source, answer.reason) == ("template", "budget")
    assert not llm.requests


async def test_global_request_limit_gives_template_budget() -> None:
    store = FakeStore()
    store.requests = 5
    llm = FakeLlm(lambda _: llm_reply(GOOD))
    answer = await explain(REQUEST, USER, deps(llm, store))
    assert (answer.source, answer.reason) == ("template", "budget")
    assert not llm.requests


async def test_budget_read_error_fails_closed() -> None:
    llm = FakeLlm(lambda _: llm_reply(GOOD))
    answer = await explain(REQUEST, USER, deps(llm, FakeStore(fail=frozenset({"usage"}))))
    assert (answer.source, answer.reason) == ("template", "budget")
    assert not llm.requests


async def test_charge_error_keeps_the_answer(caplog: pytest.LogCaptureFixture) -> None:
    llm = FakeLlm(lambda _: llm_reply(GOOD))
    with caplog.at_level(logging.WARNING):
        answer = await explain(REQUEST, USER, deps(llm, FakeStore(fail=frozenset({"charge"}))))
    assert answer.source == "llm"
    assert "charge" in caplog.text
