"""Tests for the coach eval: LLM client, run, score and noise test. No network."""

import csv
import hashlib
import json
from pathlib import Path
from typing import Any

import chess
import pytest

from premove_chess import Cp
from premove_chess.coach_facts import DictOracle
from premove_ml import coach_eval
from premove_ml.coach_eval import (
    FakeLlm,
    Pair,
    noise_test,
    pairs_sha256,
    pick_pairs,
    position_key,
    puzzle_pair,
    run,
    score,
    write_audit,
)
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


def test_dry_run_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from premove_chess import coach_facts

    monkeypatch.setattr(coach_facts, "HELD_KINDS", ())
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
    template = summary["arms"]["template"]
    assert template["reason_correct"] >= 1
    assert template["reason_error_rate"] == 0
    post = summary["arms"]["grounded_post"]
    assert 0 <= post["fallback_share"] <= 1
    assert 0 <= post["dropped_sentence_share"] <= 1
    assert summary["arms"]["raw"]["dropped_sentence_share"] is None


def rows_of(path: Path) -> list[dict[str, object]]:
    return [json.loads(line) for line in path.read_text("utf-8").splitlines()]


def test_run_merges_new_rows_and_keeps_the_others(tmp_path: Path) -> None:
    out = tmp_path / "results.jsonl"
    out.write_text(
        json.dumps({"pair_id": "old"}) + "\n" + json.dumps({"pair_id": "p1", "stale": 1}) + "\n",
        "utf-8",
    )
    run([Pair("p1", "puzzle", "good", FORK, "e4d6")], FakeLlm(), CONFIG, ORACLE, ORACLE, out)
    rows = rows_of(out)
    assert [r["pair_id"] for r in rows] == ["old", "p1"]
    assert "stale" not in rows[1]


class BrokenLlm(FakeLlm):
    def chat(self, model: str, prompt: str) -> str:
        raise LlmError("down")


def test_a_failed_rerun_keeps_the_results_file(tmp_path: Path) -> None:
    out = tmp_path / "results.jsonl"
    out.write_text(json.dumps({"pair_id": "old"}) + "\n", "utf-8")
    with pytest.raises(LlmError):
        run([Pair("p1", "puzzle", "good", FORK, "e4d6")], BrokenLlm(), CONFIG, ORACLE, ORACLE, out)
    assert [r["pair_id"] for r in rows_of(out)] == ["old"]


def test_write_audit_groups_claims_by_position(tmp_path: Path) -> None:
    pairs = [
        Pair("p1", "puzzle", "good", FORK, "e4d6"),
        Pair("d1", "dump", "blunder", HANG, "c1g5"),
    ]
    out = tmp_path / "results.jsonl"
    run(pairs, FakeLlm(), CONFIG, ORACLE, ORACLE, out)
    claims_csv, _ = write_audit(rows_of(out), tmp_path)
    with claims_csv.open(encoding="utf-8") as fh:
        urls = [row["analysis_url"] for row in csv.DictReader(fh)]
    groups = [u for i, u in enumerate(urls) if i == 0 or urls[i - 1] != u]
    assert len(groups) == len(set(urls)) == 2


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


def test_score_counts_reasons_fallbacks_and_dropped_sentences() -> None:
    reason = {"type": "purpose", "fields": {"reason": True}, "verdict": "incorrect"}
    pre = {"claims": [reason], "parse_ok": True, "sentences": ["a", "b", "c", "d"]}
    rows = [
        {"arms": {**{a: arm(1, 0, 0) for a in coach_eval.ARMS}, "grounded_pre": pre}},
        {"arms": {**{a: arm(1, 0, 0) for a in coach_eval.ARMS}, "grounded_pre": pre}},
    ]
    rows[0]["arms"]["grounded_post"] |= {"kept": [0, 1, 2], "fallback": False}
    rows[1]["arms"]["grounded_post"] |= {"kept": [], "fallback": True}
    arms = score(rows, resamples=10)["arms"]
    assert arms["grounded_pre"]["reason_incorrect"] == 2
    assert arms["grounded_pre"]["reason_error_rate"] == 1
    assert arms["raw"]["reason_error_rate"] is None
    assert arms["grounded_post"]["fallback_share"] == 0.5
    assert arms["grounded_post"]["dropped_sentence_share"] == 5 / 8
    assert arms["template"]["fallback_share"] == 0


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


def test_score_splits_engine_disagreement_from_writer_error() -> None:
    fact = "Bxg4 is the engine's best move."
    copied = {"sentence": 1, "type": "best_move", "verdict": "incorrect"}
    reworded = {"sentence": 2, "type": "best_move", "verdict": "incorrect"}
    wrong_square = {"sentence": 1, "type": "piece_on", "verdict": "incorrect"}
    right = {"sentence": 2, "type": "check", "verdict": "correct"}
    plan = {
        "claims": [copied, reworded, wrong_square, right, right],
        "parse_ok": True,
        "sentences": [fact, "Bxg4 is best."],
    }
    rows = [{"pair_id": "a", "facts": [{"text": fact}], "arms": {"plan": plan}}]
    s = score(rows, resamples=10)["arms"]["plan"]
    assert s["error_rate"] == pytest.approx(3 / 5)
    assert s["engine_disagreement"] == 1
    assert s["writer_error_rate"] == pytest.approx(2 / 4)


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


# Pairs v2


START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


def test_position_key_ignores_the_move_counters() -> None:
    assert position_key(START) == position_key(START.replace(" 0 1", " 7 30"))
    assert position_key(START) != position_key(START.replace(" w ", " b "))


def test_pick_pairs_skips_used_and_repeated_positions_and_fills_quotas() -> None:
    other = after(START, "e2e4")
    third = after(START, "d2d4")
    candidates = [
        Pair("pz:a", "puzzle", "good", START, "e2e4"),
        Pair("pz:b", "puzzle", "good", other, "e7e5"),
        Pair("pz:c", "puzzle", "good", other.replace(" 0 1", " 3 9"), "e7e5"),
        Pair("pz:d", "puzzle", "good", third, "d7d5"),
        Pair("gm:x:1", "dump", "blunder", FORK, "e4d6"),
        Pair("gm:y:1", "dump", "other", HANG, "c1g5"),
        Pair("gm:z:1", "dump", "other", after(HANG, "e1e2"), "h6h5"),
    ]
    quotas = {("puzzle", "good"): 2, ("dump", "blunder"): 1, ("dump", "other"): 1}
    picked = pick_pairs(candidates, quotas, used={position_key(START), position_key(HANG)})
    assert [p.pair_id for p in picked] == ["pz:b", "pz:d", "gm:x:1", "gm:z:1"]


def test_pick_pairs_raises_when_a_quota_is_short() -> None:
    candidates = [Pair("pz:a", "puzzle", "good", START, "e2e4")]
    with pytest.raises(ValueError, match="puzzle/good"):
        pick_pairs(candidates, {("puzzle", "good"): 2}, used=set())


def test_v2_pairs_exist_only_for_the_test_split(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="test split"):
        coach_eval.load_pairs("validation", tmp_path, version="v2")


def test_v2_pairs_skip_every_v1_position(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    v1 = {"validation": [Pair("pz:v", "puzzle", "good", START, "e2e4")], "test": []}
    for split, pairs in v1.items():
        coach_eval.write_pairs(tmp_path / f"pairs-v1-{split}.jsonl", pairs)
    seen: dict[str, object] = {}

    def fake_build(split: str, **kw: object) -> list[Pair]:
        seen.update(kw, split=split)
        return [Pair("pz:n", "puzzle", "good", HANG, "c1g5")]

    monkeypatch.setattr(coach_eval, "build_pairs", fake_build)
    pairs = coach_eval.load_pairs("test", tmp_path, version="v2")
    assert [p.pair_id for p in pairs] == ["pz:n"]
    assert seen["split"] == "test"
    assert seen["used"] == {position_key(START)}
    assert (tmp_path / "pairs-v2-test.jsonl").exists()


def test_v4_pairs_skip_every_earlier_test_position(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    old = {
        "v1-validation": Pair("pz:v", "puzzle", "good", START, "e2e4"),
        "v1-test": Pair("pz:t", "puzzle", "good", HANG, "c1g5"),
        "v2-test": Pair("pz:u", "puzzle", "good", after(START, "e2e4"), "e7e5"),
        "v3-test": Pair("pz:w", "puzzle", "good", after(HANG, "e1e2"), "h6h5"),
    }
    for name, pair in old.items():
        coach_eval.write_pairs(tmp_path / f"pairs-{name}.jsonl", [pair])
    seen: dict[str, object] = {}

    def fake_build(split: str, **kw: object) -> list[Pair]:
        seen.update(kw, split=split)
        return [Pair("pz:n", "puzzle", "good", START, "d2d4")]

    monkeypatch.setattr(coach_eval, "build_pairs", fake_build)
    assert [p.pair_id for p in coach_eval.load_pairs("test", tmp_path, "v4")] == ["pz:n"]
    assert seen["used"] == {position_key(p.fen) for p in old.values()}
    assert seen["sizes"] == coach_eval.SIZES_V3["test"]
    assert seen["source"] == "test"
    with pytest.raises(ValueError, match="test split"):
        coach_eval.load_pairs("validation", tmp_path, "v4")


def test_pairs_sha256_is_the_file_digest(tmp_path: Path) -> None:
    path = tmp_path / "pairs.jsonl"
    coach_eval.write_pairs(path, [Pair("pz:a", "puzzle", "good", START, "e2e4")])
    assert pairs_sha256(path) == hashlib.sha256(path.read_bytes()).hexdigest()


def test_file_stem_names_the_pairs_version_only_when_not_v1() -> None:
    assert coach_eval.file_stem("test", "v1") == f"{coach_eval.PROMPTS_VERSION}-test"
    assert coach_eval.file_stem("test", "v2") == f"{coach_eval.PROMPTS_VERSION}-test-pairs-v2"


# G1b: template-only runs and the deep oracle.


def test_template_only_run_judges_one_arm(tmp_path: Path) -> None:
    out = tmp_path / "results.jsonl"
    llm = FakeLlm()
    pairs = [Pair("p1", "puzzle", "good", FORK, "e4d6")]
    assert run(pairs, llm, CONFIG, ORACLE, ORACLE, out, deep_oracle=ORACLE, arms="template")
    rows: list[dict[str, Any]] = rows_of(out)
    assert set(rows[0]["arms"]) == {"template"}
    summary = score(rows)
    assert set(summary["arms"]) == {"template"}
    assert summary["arms"]["template"]["incorrect"] == 0
    assert summary["diff_interval"] is None


def test_deep_oracle_drops_facts_the_depths_disagree_on(tmp_path: Path) -> None:
    out = tmp_path / "results.jsonl"
    deep = DictOracle({**ORACLE.rows, FORK: (Cp(900), ["e4c5", "e8d8"])})
    pairs = [Pair("p1", "puzzle", "good", FORK, "e4d6")]
    run(pairs, FakeLlm(), CONFIG, ORACLE, ORACLE, out, deep_oracle=deep, arms="template")
    row: dict[str, Any] = rows_of(out)[0]
    kinds = [f["kind"] for f in row["facts"]]
    assert "best" not in kinds
    assert "line" in kinds


def test_file_stem_marks_template_only_runs() -> None:
    stem = coach_eval.file_stem("test", "v1", arms="template")
    assert stem == f"{coach_eval.PROMPTS_VERSION}-test-template"


# G2d2: the plan arm.


def test_plan_run_judges_the_plan_and_template_arms(tmp_path: Path) -> None:
    out = tmp_path / "results.jsonl"
    llm = FakeLlm()
    pairs = [Pair("p1", "puzzle", "good", FORK, "e4d6")]
    assert run(pairs, llm, CONFIG, ORACLE, ORACLE, out, deep_oracle=ORACLE, arms="plan")
    row: dict[str, Any] = rows_of(out)[0]
    assert set(row["arms"]) == {"template", "plan"}
    plan = row["arms"]["plan"]
    assert plan["items"] == len(plan["plan"]) >= 2
    assert plan["templated"] == 0
    assert plan["claims"]
    summary = score([row])
    assert summary["arms"]["plan"]["template_item_share"] == 0
    assert summary["arms"]["plan"]["incorrect"] == 0
    assert summary["arms"]["template"]["template_item_share"] is None


def test_plan_items_fall_back_when_the_reply_is_not_json(tmp_path: Path) -> None:
    class Broken(FakeLlm):
        def chat(self, model: str, prompt: str) -> str:
            return "no json here" if '{"sentences"' in prompt else super().chat(model, prompt)

    out = tmp_path / "results.jsonl"
    pairs = [Pair("p1", "puzzle", "good", FORK, "e4d6")]
    run(pairs, Broken(), CONFIG, ORACLE, ORACLE, out, deep_oracle=ORACLE, arms="plan")
    row: dict[str, Any] = rows_of(out)[0]
    plan = row["arms"]["plan"]
    assert plan["templated"] == plan["items"]
    assert plan["fallback"] is True
