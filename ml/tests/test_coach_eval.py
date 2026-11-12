"""Tests for the coach eval: LLM client, claim check, run, score and noise test. No network."""

import json
from pathlib import Path

import chess
import pytest

from premove_chess import Cp
from premove_ml import coach_eval
from premove_ml.coach_eval import (
    FakeLlm,
    Pair,
    claim_check,
    noise_test,
    puzzle_pair,
    run,
    score,
    split_sentences,
)
from premove_ml.coach_facts import DictOracle, Fact
from premove_ml.coach_llm import CallCapError, Config, ConfigError, LlmClient, LlmError, load_config

KEY = "AIzaFAKEKEY0123456789abcdefXYZ"
CONFIG = Config("https://llm.test/v1/", KEY, "gen-small", "judge-big")
FORK = "2r1k3/8/8/8/4N3/8/8/4K3 w - - 0 1"
HANG = "4k3/8/7p/8/8/8/8/2B1K3 w - - 0 1"


def after(fen: str, *ucis: str) -> str:
    board = chess.Board(fen)
    for uci in ucis:
        board.push_uci(uci)
    return board.fen()


FACTS = [
    Fact("F1", "move", "White plays Nd6+."),
    Fact("F2", "check", "Nd6+ gives check."),
    Fact("F3", "theme", "The line after Nd6+ contains the theme fork. The rook is on c8."),
]


# Sentences and the claim check


def test_split_sentences_moves_citations_before_the_period() -> None:
    assert split_sentences("White plays Nd6+. [F1] It is check [F2].") == [
        "White plays Nd6+ [F1].",
        "It is check [F2].",
    ]


def test_split_sentences_drops_markdown_but_keeps_mate_signs() -> None:
    assert split_sentences("**Qh8#** wins.\n- Black resigns.") == ["Qh8# wins.", "Black resigns."]


def test_claim_check_keeps_cited_sentences_only() -> None:
    text = (
        "White plays Nd6+ [F1]. It forks the king and the rook on c8 [F3]. "
        "The queen on h5 is lost [F9]. Black is fine. The rook on a8 hangs [F3]."
    )
    result = claim_check(text, FACTS)
    assert result.sentences == [
        "White plays Nd6+.",
        "It forks the king and the rook on c8.",
        "The queen on h5 is lost.",
        "Black is fine.",
        "The rook on a8 hangs.",
    ]
    assert result.kept == [0, 1]
    assert not result.fallback


def test_claim_check_drops_a_move_absent_from_its_facts() -> None:
    assert claim_check("White plays Qh5 [F1].", FACTS).kept == []


def test_claim_check_falls_back_when_every_sentence_drops() -> None:
    result = claim_check("Black is fine. White is lost.", FACTS)
    assert result.kept == []
    assert result.fallback


# LLM client


class Transport:
    def __init__(self, answers: list[tuple[int, bytes]]) -> None:
        self.answers, self.calls = answers, 0
        self.headers: list[dict[str, str]] = []

    def __call__(
        self, url: str, body: bytes | None, headers: dict[str, str], timeout: float
    ) -> tuple[int, bytes]:
        self.calls += 1
        self.headers.append(headers)
        return self.answers.pop(0)


def ok(text: str) -> tuple[int, bytes]:
    return 200, json.dumps({"choices": [{"message": {"content": text}}]}).encode()


def client(tmp_path: Path, transport: Transport, **kw: object) -> LlmClient:
    return LlmClient(CONFIG, tmp_path / "cache", transport=transport, sleep=lambda s: None, **kw)  # type: ignore[arg-type]


def test_cache_hit_skips_the_call_and_holds_no_key(tmp_path: Path) -> None:
    transport = Transport([ok("hello")])
    llm = client(tmp_path, transport)
    assert llm.chat("gen-small", "prompt") == "hello"
    assert llm.chat("gen-small", "prompt") == "hello"
    assert transport.calls == 1
    assert (llm.live, llm.cached) == (1, 1)
    assert transport.headers[0]["Authorization"] == f"Bearer {KEY}"
    for path in (tmp_path / "cache").rglob("*"):
        if path.is_file():
            assert KEY[:8] not in path.read_text("utf-8")


def test_qwen_runs_without_reasoning_and_tokens_are_counted(tmp_path: Path) -> None:
    sent: list[dict[str, object]] = []

    def transport(
        url: str, body: bytes | None, headers: dict[str, str], timeout: float
    ) -> tuple[int, bytes]:
        sent.append(json.loads(body or b"{}"))
        answer = {"choices": [{"message": {"content": "ok"}}], "usage": {"total_tokens": 42}}
        return 200, json.dumps(answer).encode()

    llm = LlmClient(CONFIG, tmp_path / "cache", transport=transport, sleep=lambda s: None)
    llm.chat("qwen/qwen3.8-27b", "p")
    llm.chat("other-model", "p")
    assert sent[0]["reasoning_effort"] == "none"
    assert "reasoning_effort" not in sent[1]
    assert llm.tokens == {"qwen/qwen3.8-27b": 42, "other-model": 42}


def test_call_cap_stops_live_calls(tmp_path: Path) -> None:
    llm = client(tmp_path, Transport([ok("a")]), max_calls=1)
    llm.chat("gen-small", "one")
    with pytest.raises(CallCapError):
        llm.chat("gen-small", "two")


def test_retries_on_429_then_succeeds(tmp_path: Path) -> None:
    transport = Transport([(429, b"{}"), (503, b"{}"), ok("fine")])
    assert client(tmp_path, transport).chat("gen-small", "p") == "fine"
    assert transport.calls == 3


def test_error_message_holds_no_part_of_the_key(tmp_path: Path) -> None:
    body = json.dumps({"error": {"message": f"API key {KEY} not valid"}}).encode()
    with pytest.raises(LlmError) as err:
        client(tmp_path, Transport([(400, body)])).chat("gen-small", "p")
    message = str(err.value)
    assert "HTTP 400" in message
    assert "gen-small" in message
    for i in range(len(KEY) - 5):
        assert KEY[i : i + 6] not in message


def test_load_config_reads_only_its_names(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text(
        "OTHER_SECRET=nope\nCOACH_EVAL_BASE_URL=https://x.test/\n"
        f"COACH_EVAL_API_KEY={KEY}\nCOACH_EVAL_GEN_MODEL=g\nCOACH_EVAL_JUDGE_MODEL=j\n",
        "utf-8",
    )
    config = load_config({"COACH_EVAL_GEN_MODEL": "from-env"}, env)
    assert config == Config("https://x.test/", KEY, "from-env", "j")
    assert KEY not in repr(config)


def test_load_config_names_a_placeholder_variable_never_its_value(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text(f"COACH_EVAL_API_KEY={KEY}\nCOACH_EVAL_GEN_MODEL=changeme\n", "utf-8")
    with pytest.raises(ConfigError) as err:
        load_config({}, env)
    message = str(err.value)
    assert "COACH_EVAL_BASE_URL" in message
    for i in range(len(KEY) - 5):
        assert KEY[i : i + 6] not in message


# Pairs


def test_puzzle_pair_move_is_legal_in_its_position() -> None:
    start = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    fen, move = puzzle_pair(start, "e2e4 e7e5 g1f3")
    board = chess.Board(fen)
    assert board.turn == chess.BLACK
    assert chess.Move.from_uci(move) in board.legal_moves
    assert move == "e7e5"


# Run and score


ORACLE = DictOracle(
    {
        HANG: (Cp(300), ["e1e2"]),
        after(HANG, "c1g5"): (Cp(0), ["h6g5"]),
        after(HANG, "c1g5", "h6g5"): (Cp(-300), ["e1e2"]),
        FORK: (Cp(500), ["e4d6", "e8e7", "d6c8"]),
        after(FORK, "e4d6"): (Cp(500), ["e8e7", "d6c8"]),
        after(FORK, "e4d6", "e8e7"): (Cp(500), ["d6c8"]),
        after(FORK, "e4d6", "e8e7", "d6c8"): (Cp(900), ["e7d7"]),
    }
)


def test_dry_run_end_to_end(tmp_path: Path) -> None:
    pairs = [
        Pair("p1", "puzzle", "good", FORK, "e4d6"),
        Pair("d1", "dump", "blunder", HANG, "c1g5"),
    ]
    out = tmp_path / "results.jsonl"
    done = run(pairs, FakeLlm(), CONFIG, ORACLE, ORACLE, out)
    assert done == 2
    rows = [json.loads(line) for line in out.read_text("utf-8").splitlines()]
    assert [r["pair_id"] for r in rows] == ["p1", "d1"]
    for row in rows:
        assert set(row["arms"]) == set(coach_eval.ARMS)
        assert row["arms"]["template"]["claims"]
    summary = score(rows)
    assert summary["arms"]["raw"]["incorrect"] >= 1
    assert summary["arms"]["template"]["incorrect"] == 0


def arm(
    correct: int, incorrect: int, unverifiable: int, theme_incorrect: int = 0
) -> dict[str, object]:
    claims = (
        [{"type": "check", "verdict": "correct"}] * correct
        + [{"type": "check", "verdict": "incorrect"}] * (incorrect - theme_incorrect)
        + [{"type": "theme", "verdict": "incorrect"}] * theme_incorrect
        + [{"type": "other", "verdict": "unverifiable"}] * unverifiable
    )
    return {"claims": claims, "parse_ok": True}


def test_score_on_fixed_numbers() -> None:
    rows = [
        {"pair_id": "a", "arms": {a: arm(3, 1, 1, theme_incorrect=1) for a in coach_eval.ARMS}},
        {"pair_id": "b", "arms": {a: arm(1, 1, 0) for a in coach_eval.ARMS}},
    ]
    s = score(rows, resamples=200)["arms"]["raw"]
    assert (s["correct"], s["incorrect"], s["unverifiable"]) == (4, 2, 1)
    assert s["error_rate"] == pytest.approx(2 / 6)
    assert s["verifiable_per_answer"] == pytest.approx(3.0)
    assert s["error_rate_without_theme"] == pytest.approx(1 / 5)
    low, high = s["interval"]
    assert 0 <= low <= 2 / 6 <= high <= 1


def test_noise_test_flags_each_rule() -> None:
    quiet = {
        "diff_interval": [5.0, 15.0],
        "arms": {"template": {"error_rate": 0.0}},
        "invalid_json_share": 0.0,
    }
    audit = {"agreement": 0.9, "missed": {"raw": 1, "grounded_pre": 1}}
    assert noise_test(quiet, audit) == []
    noisy = {
        "diff_interval": [0.0, 25.0],
        "arms": {"template": {"error_rate": 0.1}},
        "invalid_json_share": 0.2,
    }
    bad = {"agreement": 0.7, "missed": {"raw": 3, "grounded_pre": 0}}
    assert len(noise_test(noisy, bad)) == 5
