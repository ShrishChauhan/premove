r"""Coach evaluation (E7): raw LLM vs the engine-grounded pipeline, by share of incorrect claims.

The ACT-Eval data was not public on Nov 12, 2026. This module copies its method on our own CC0
positions: 50 puzzle positions and 50 dump positions per test run.

Four arms answer the same pairs:
- raw: a small LLM explains the move from the FEN alone.
- grounded_pre: the same LLM verbalizes engine facts only (`coach_facts`).
- grounded_post: `grounded_pre` after the claim check drops uncited sentences.
- template: code joins the facts, no LLM. It checks the judge and must score near 0%.

The judge has two stages. A stronger LLM rewrites each sentence as typed claims. Code checks
each claim with a deeper engine (`coach_claims`). Error rate: incorrect / (correct +
incorrect). The interval resamples pairs, so claims from one answer move together.

Run from the repo root. Try a dry run first (fake LLM, real engine, no key):

    uv run --package premove-ml python -m premove_ml.coach_eval run --split validation --limit 5 --dry-run
"""

import argparse
import csv
import hashlib
import json
import os
import random
import re
import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Protocol

import chess

from premove_chess.coach_check import GROUNDED_PROMPT, claim_check, split_sentences
from premove_chess.coach_facts import EngineOracle, Fact, Oracle, facts, template_text
from premove_chess.coach_plan import PLAN_PROMPT, answer_plan, plan_check, plan_listing
from premove_chess.tablebase import Tablebase
from premove_chess.themes import puzzle_start
from premove_ml.cloud_eval import CloudEvalOracle
from premove_ml.coach_claims import guard_claims, is_reason, parse_claims, verify_all
from premove_ml.coach_llm import CallCapError, Config, LlmClient, LlmError, load_config
from premove_ml.paths import DATA_DIR, MLRUNS_DIR
from premove_ml.tablebase import LichessTablebase

PROMPTS_VERSION = "v10"
"""v2 adds the reasoning facts, claim types and checks. Frozen on Dec 1, 2026.
v3 (G1a, Dec 9, 2026) adds the pin and discovered facts and claim types, and the legal
hanging check. v4 (G2a1) adds fork, skewer, battery, sole_defender, overloaded and blocks.
v9 (G2f3) adds the plan check v3 rules to the plan prompt.
v10 tells the judge to extract only fields the sentence states, and `guard_claims` enforces it.
Cache keys change with each version."""
PAIRS_VERSION = "v1"
"""The default pairs version. v1 is the E7 pairs, also used for validation."""
PAIR_SETS = ("v1", "v2", "v3", "v4")
"""v2: fresh test pairs for the gate (Cowork review, Dec 1, 2026). v4: fresh test pairs (G2f3)."""
ARMS = ("raw", "grounded_pre", "grounded_post", "template", "plan")
JUDGED_ARMS = ("raw", "grounded_pre", "template", "plan")
RUN_ARMS = ("all", "template", "plan")
"""Run modes: every arm, the template arm only, or the template and plan arms (G2d2)."""
"""Arms with their own judge call. `grounded_post` reuses the `grounded_pre` claims."""
SIZES = {"validation": (6, 4), "test": (50, 50)}
"""Puzzle pairs and dump pairs per split."""
SIZES_V3 = {"calibration": (300, 300), "test": (100, 100)}
"""Pairs v3 (G2f): a calibration set from the validation sources and 200 fresh test pairs."""
MONTH = "2026-10"
FACTS_NODES = 100_000
DEEP_NODES = 300_000
"""The second depth of the facts (G1b), when the Lichess eval DB has no deep eval."""
"""Nodes per facts search: the session player's item depth (`ITEM_LIMIT` in
web/lib/session/engine.ts), so the eval scores the facts the product shows."""
VERIFY_FACTOR = 10
"""The verifier searches this many times more nodes than the facts engine."""
OUT_DIR = DATA_DIR / "coach-eval"

RAW_PROMPT = """You are a chess coach.
Position (FEN): {fen}
{side} to move plays {san}.
Explain in 2 to 4 short sentences why this move is good or bad. Name concrete pieces, squares and moves.
Write plain text, with no markdown and no move numbers."""

JUDGE_PROMPT = """You turn chess commentary into typed claims. You never judge whether a claim is true.
Keep every factual statement, even one you think is false. Split a sentence into several claims when it says several things.

Position before the move (FEN): {fen}
{side} to move played {san}.

Claim types, with their JSON fields:
- piece_on: color, piece (pawn, knight, bishop, rook, queen, king), square, when (before or after the move)
- attacks: square (the attacking piece), target (the attacked square), when
- hanging: square (a piece that can be won), when
- pin: pinner (square of the pinning piece), pinned (square of the pinned piece), behind (square of the piece behind it, optional), when
- discovered: move (leave out for the played move), slider (square of the piece whose line the move opens), target (square it now attacks)
- fork: square (the forking piece), targets (list of the attacked squares), when
- skewer: slider (square of the skewering piece), front (square of the piece in front), behind (square of the piece behind), when
- battery: pieces (list of the two squares), when
- sole_defender: defender (square), target (square of the defended piece), when
- overloaded: square (the overloaded piece), targets (list of the squares it alone defends), when
- blocks: move (leave out for the played move), slider (square of the enemy piece whose line is blocked), target (square it attacked before)
- check: move (SAN, leave out for the played move)
- capture: move (SAN, leave out for the played move), piece (the captured piece type)
- mate_in: color (the side that mates), n (moves)
- best_move: move (leave out for the played move), is_best (true or false)
- move_quality: move (leave out for the played move), quality (best, good, inaccuracy, mistake, blunder), cost (the win-chance points the move loses, when the text gives them; a cost is never a win_chance), quality_bound ("at least" or "at worst", only when the text says so before the quality), cost_bound ("at least", only when the text says so before the cost)
- eval: color, and win_chance (a number from 0 to 100) when the text gives one. Otherwise state: better, equal, drawn or worse, meaning how that side stands against the other side after the played move, not a change from before. "Wins with best play" is better, "loses with best play" is worse
- result: color, from and to (each win, draw or loss), when the text says the played move changes that side's result with best play
- line: moves (a list of SAN moves, in order, from the position before or after the played move)
- material: color, change (wins or loses), amount (pawns, optional)
- theme: name (fork, pin, skewer, discoveredAttack, doubleCheck, hangingPiece, trappedPiece, backRankMate, mateIn1, mateIn2, or another name)
- defends: square (the defending piece), target (the defended square), when
- threat: color (the side that threatens), move (SAN of the threatened move, as if that side moved next)
- prevents: threat (SAN of the other side's move that the played move stops)
- refutes: color (the side that replies), move (SAN of the reply that refutes the played move)
- purpose: move (leave out for the played move), purpose (develops, connects_rooks, prepares_castling, controls, or another purpose), square (for controls)
- other: text (any statement no type fits, such as a plan or an opinion)

Extract only fields the sentence states. Never add an origin square, a captured piece or any other square or piece the sentence does not name. A SAN move names its piece and its destination square only.
Add "reason": true to any claim the text gives as a reason, with words such as because, so, to, as or which.
Write moves in SAN exactly as the text writes them. Leave out a field you do not know.
When a sentence names no side, use the side that played the move.
Answer with JSON only, in this form:
{{"claims": [{{"sentence": 1, "type": "check", "move": "Nd6+"}}]}}

Sentences:
{sentences}"""


class Llm(Protocol):
    """What the run needs from an LLM client: a chat call and call counts."""

    live: int
    cached: int

    def chat(self, model: str, prompt: str) -> str:
        """One answer to one prompt."""
        ...


@dataclass(frozen=True)
class Pair:
    """One position and move to explain. `fen` is the board before the move."""

    pair_id: str
    source: str
    label: str
    fen: str
    move_uci: str


class BudgetError(Exception):
    """The next pair could pass the token budget. Rerun with a new budget later."""


def puzzle_pair(fen: str, moves: str) -> tuple[str, str]:
    """A puzzle's position and move: the board after `Moves[0]` and the move `Moves[1]`."""
    board, line = puzzle_start(fen, moves)
    if not line:
        raise ValueError("puzzle has no solver move")
    return board.fen(), line[0]


def _prompt_args(pair: Pair) -> dict[str, str]:
    board = chess.Board(pair.fen)
    return {
        "fen": pair.fen,
        "side": "White" if board.turn == chess.WHITE else "Black",
        "san": board.san(chess.Move.from_uci(pair.move_uci)),
    }


def _judge(
    llm: Llm,
    config: Config,
    pair: Pair,
    sentences: Sequence[str],
    oracle: Oracle,
    tablebase: Tablebase | None = None,
) -> dict[str, Any]:
    numbered = "\n".join(f"{i}: {s}" for i, s in enumerate(sentences, 1))
    answer = llm.chat(
        config.judge_model, JUDGE_PROMPT.format(**_prompt_args(pair), sentences=numbered)
    )
    claims, ok = parse_claims(answer)
    claims = guard_claims(claims, sentences)
    verdicts = verify_all(claims, pair.fen, pair.move_uci, oracle, tablebase)
    return {
        "sentences": list(sentences),
        "parse_ok": ok,
        "claims": [{**asdict(c), "verdict": v} for c, v in zip(claims, verdicts, strict=True)],
    }


def evaluate_pair(
    pair: Pair,
    llm: Llm,
    config: Config,
    facts_oracle: Oracle,
    verify_oracle: Oracle,
    deep_oracle: Oracle | None = None,
    arms: str = "all",
    tablebase: Tablebase | None = None,
) -> dict[str, Any]:
    """The arms of one pair, judged. `arms` is a `RUN_ARMS` mode.

    The tablebase, when given, feeds both the facts and the judge (G2b).
    """
    args = _prompt_args(pair)
    found = facts(pair.fen, pair.move_uci, facts_oracle, deep=deep_oracle, tablebase=tablebase)
    row = {**asdict(pair), "facts": [asdict(f) for f in found]}
    template_arm = {
        "text": template_text(found),
        **_judge(llm, config, pair, [f.text for f in found], verify_oracle, tablebase),
    }
    if arms == "template":
        return {**row, "arms": {"template": template_arm}}
    plan_arm = _plan_arm(pair, found, llm, config, verify_oracle, tablebase)
    if arms == "plan":
        return {**row, "arms": {"template": template_arm, "plan": plan_arm}}
    listing = "\n".join(f"{f.id}: {f.text}" for f in found)
    raw = llm.chat(config.gen_model, RAW_PROMPT.format(**args))
    grounded = llm.chat(config.gen_model, GROUNDED_PROMPT.format(**args, facts=listing))
    check = claim_check(grounded, found)
    result: dict[str, Any] = {
        "raw": {
            "text": raw,
            **_judge(llm, config, pair, split_sentences(raw), verify_oracle, tablebase),
        },
        "grounded_pre": {
            "text": grounded,
            **_judge(llm, config, pair, check.sentences, verify_oracle, tablebase),
        },
        "template": template_arm,
        "plan": plan_arm,
    }
    if check.fallback:
        post = {**result["template"]}
    else:
        pre = result["grounded_pre"]
        post = {
            "text": " ".join(check.sentences[i] for i in check.kept),
            "sentences": [check.sentences[i] for i in check.kept],
            "parse_ok": pre["parse_ok"],
            "claims": [c for c in pre["claims"] if c["sentence"] - 1 in check.kept],
        }
    result["grounded_post"] = {**post, "kept": check.kept, "fallback": check.fallback}
    return {**row, "arms": result}


def _plan_arm(
    pair: Pair,
    found: Sequence[Fact],
    llm: Llm,
    config: Config,
    verify_oracle: Oracle,
    tablebase: Tablebase | None,
) -> dict[str, Any]:
    """The plan arm (G2d): code picks the facts, the LLM phrases them, sentence check v2.

    Every plan item reaches the answer: a failed or missing sentence gets its template.
    `templated` counts those items. `fallback` is true when every item is a template.
    """
    after = chess.Board(pair.fen)
    after.push_uci(pair.move_uci)
    plan = answer_plan(found, after)
    listing = plan_listing(plan)
    reply = llm.chat(config.gen_model, PLAN_PROMPT.format(**_prompt_args(pair), facts=listing))
    checked = plan_check(reply, plan)
    sentences = [s.text for s in checked.sentences]
    return {
        "text": " ".join(sentences),
        **_judge(llm, config, pair, sentences, verify_oracle, tablebase),
        "plan": [f.id for f in plan.facts],
        "unclear": plan.unclear,
        "items": checked.items,
        "templated": checked.templated,
        "fallback": checked.templated == checked.items,
    }


def run(
    pairs: Sequence[Pair],
    llm: Llm,
    config: Config,
    facts_oracle: Oracle,
    verify_oracle: Oracle,
    out: Path,
    max_tokens: int | None = None,
    deep_oracle: Oracle | None = None,
    arms: str = "all",
    tablebase: Tablebase | None = None,
) -> int:
    """Evaluate pairs in order and merge one JSON line per finished pair into the results.

    Args:
        pairs: The pairs, in order.
        llm: The LLM client.
        config: The model names.
        facts_oracle: The facts engine.
        verify_oracle: The deeper verifier engine.
        out: The results file. A finished pair replaces its old row. Rows of other pairs
            stay, so a failed rerun never empties the file (issue 174).
        max_tokens: Live tokens any one model may use in this run. The run stops before a
            pair when the largest pair so far could pass it.
        deep_oracle: The second depth of the facts (G1b). None trusts one depth.
        arms: A `RUN_ARMS` mode. "template" makes no generation calls. "plan" runs the
            template and plan arms only.
        tablebase: Exact endgame outcomes for the facts and the judge (G2b).

    Returns:
        The number of finished pairs. A call cap, the token budget or an LLM error stops the
        run after the file is written. A rerun repeats finished pairs from the cache at no
        call cost.
    """
    rows = []
    worst = 0
    try:
        for pair in pairs:
            used = dict(getattr(llm, "tokens", {}))
            if max_tokens is not None and any(n + worst > max_tokens for n in used.values()):
                raise BudgetError(f"Token budget {max_tokens} reached. Rerun later.")
            rows.append(
                evaluate_pair(
                    pair,
                    llm,
                    config,
                    facts_oracle,
                    verify_oracle,
                    deep_oracle,
                    arms,
                    tablebase,
                )
            )
            now = getattr(llm, "tokens", {})
            worst = max([worst, *(now.get(m, 0) - used.get(m, 0) for m in now)])
    finally:
        merged = {r["pair_id"]: r for r in (_read_rows(out) if out.exists() else [])}
        merged |= {r["pair_id"]: r for r in rows}
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in merged.values()),
            "utf-8",
            newline="\n",
        )
    return len(rows)


# Score


def _counts(arm: Mapping[str, Any]) -> tuple[int, int, int, int, int]:
    """correct, incorrect, unverifiable, theme verifiable, theme incorrect."""
    c = i = u = tv = ti = 0
    for claim in arm["claims"]:
        v, theme = claim["verdict"], claim["type"] == "theme"
        c += v == "correct"
        i += v == "incorrect"
        u += v == "unverifiable"
        tv += theme and v != "unverifiable"
        ti += theme and v == "incorrect"
    return c, i, u, tv, ti


ENGINE_TYPES = (
    "best_move",
    "move_quality",
    "eval",
    "mate_in",
    "result",
    "line",
    "material",
    "hanging",
    "theme",
)
"""Claim types whose verdict comes from the verifier engine or the tablebase."""


def _disagreements(row: Mapping[str, Any], a: str) -> int:
    """Wrong engine claims from a sentence that copies a fact word for word (v10).

    The writer said what the facts engine said, so the facts engine and the verifier disagree.
    """
    texts = {f["text"] for f in row.get("facts", [])}
    sentences = row["arms"][a].get("sentences", [])
    return sum(
        c["verdict"] == "incorrect"
        and c["type"] in ENGINE_TYPES
        and 1 <= c.get("sentence", 0) <= len(sentences)
        and sentences[c["sentence"] - 1] in texts
        for c in row["arms"][a]["claims"]
    )


def _reason_counts(arm: Mapping[str, Any]) -> tuple[int, int]:
    """Correct and incorrect reasoning claims (`is_reason`)."""
    verdicts = [c["verdict"] for c in arm["claims"] if is_reason(c)]
    return verdicts.count("correct"), verdicts.count("incorrect")


def _dropped(rows: Sequence[Mapping[str, Any]], a: str) -> float | None:
    """Share of `grounded_pre` sentences the claim check dropped. None for an unchecked arm."""
    checked = [r for r in rows if "kept" in r["arms"][a]]
    total = sum(len(r["arms"]["grounded_pre"]["sentences"]) for r in checked)
    kept = sum(len(r["arms"][a]["kept"]) for r in checked)
    return (total - kept) / total if checked and total else None


def _templated(rows: Sequence[Mapping[str, Any]], a: str) -> float | None:
    """Share of plan items said by their template sentence. None for an arm without a plan."""
    planned = [r["arms"][a] for r in rows if "items" in r["arms"][a]]
    items = sum(p["items"] for p in planned)
    return sum(p["templated"] for p in planned) / items if items else None


def _rate(per_pair: Sequence[tuple[int, ...]]) -> float | None:
    c = sum(p[0] for p in per_pair)
    i = sum(p[1] for p in per_pair)
    return i / (c + i) if c + i else None


def _interval(values: Sequence[float]) -> list[float] | None:
    if not values:
        return None
    ordered = sorted(values)
    return [
        ordered[int(0.025 * len(ordered))],
        ordered[min(int(0.975 * len(ordered)), len(ordered) - 1)],
    ]


def score(
    rows: Sequence[Mapping[str, Any]],
    resamples: int = 1000,
    seed: int = 0,
    names: Sequence[str] = ARMS,
) -> dict[str, Any]:
    """Score the judged answers of the arms in `names`.

    Returns:
        Per-arm counts, error rate and 95% bootstrap interval over pairs. The gate uses the
        error rate. `engine_disagreement` counts wrong engine claims that copy a fact, and
        `writer_error_rate` leaves them out (v10). Reasoning claims
        also get their own counts and error rate. Per arm, the share of answers that fell back
        to the template and the share of sentences the claim check dropped. Also the raw minus
        grounded_pre gap in points, and the share of invalid judge answers.
    """
    present = [a for a in names if rows and all(a in r["arms"] for r in rows)]
    per = {a: [_counts(r["arms"][a]) for r in rows] for a in present}
    rng = random.Random(seed)
    draws = [[rng.randrange(len(rows)) for _ in rows] for _ in range(resamples)] if rows else []
    arms: dict[str, Any] = {}
    for a in present:
        c, i, u, tv, ti = (sum(p[k] for p in per[a]) for k in range(5))
        boot = [r for d in draws if (r := _rate([per[a][j] for j in d])) is not None]
        reasons = [_reason_counts(r["arms"][a]) for r in rows]
        rc, ri = sum(x[0] for x in reasons), sum(x[1] for x in reasons)
        fallbacks = sum(bool(r["arms"][a].get("fallback")) for r in rows)
        dis = sum(_disagreements(r, a) for r in rows)
        arms[a] = {
            "answers": len(rows),
            "correct": c,
            "incorrect": i,
            "unverifiable": u,
            "error_rate": i / (c + i) if c + i else None,
            "interval": _interval(boot),
            "engine_disagreement": dis,
            "writer_error_rate": (i - dis) / (c + i - dis) if c + i - dis else None,
            "verifiable_per_answer": (c + i) / len(rows) if rows else None,
            "unverifiable_share": u / (c + i + u) if c + i + u else None,
            "theme_error_rate": ti / tv if tv else None,
            "error_rate_without_theme": (i - ti) / (c + i - tv) if c + i - tv else None,
            "parse_failures": sum(not r["arms"][a]["parse_ok"] for r in rows),
            "fallbacks": fallbacks,
            "reason_correct": rc,
            "reason_incorrect": ri,
            "reason_error_rate": ri / (rc + ri) if rc + ri else None,
            "fallback_share": fallbacks / len(rows) if rows else None,
            "dropped_sentence_share": _dropped(rows, a),
            "template_item_share": _templated(rows, a),
        }
    diffs = []
    for d in draws if {"raw", "grounded_pre"} <= set(present) else []:
        raw, pre = _rate([per["raw"][j] for j in d]), _rate([per["grounded_pre"][j] for j in d])
        if raw is not None and pre is not None:
            diffs.append(100 * (raw - pre))
    judged = [r["arms"][a]["parse_ok"] for r in rows for a in JUDGED_ARMS if a in present]
    return {
        "pairs": len(rows),
        "arms": arms,
        "diff_interval": _interval(diffs),
        "invalid_json_share": judged.count(False) / len(judged) if judged else None,
    }


def noise_test(summary: Mapping[str, Any], audit: Mapping[str, Any] | None) -> list[str]:
    """The decision 3 rules, fixed before the run. Empty means the free tier result stands."""
    reasons = []
    diff = summary.get("diff_interval")
    if diff is None or diff[1] - diff[0] > 20:
        reasons.append("The raw minus grounded interval is wider than 20 points.")
    template = summary["arms"]["template"]["error_rate"]
    if template is None or template > 0.05:
        reasons.append("The template arm scores over 5% incorrect.")
    share = summary.get("invalid_json_share")
    if share is None or share > 0.10:
        reasons.append("The judge returned invalid JSON on over 10% of answers.")
    if audit is None:
        reasons.append("The hand audit is not done.")
        return reasons
    if audit.get("agreement") is None or audit["agreement"] < 0.8:
        reasons.append("The hand audit agrees with the judge on under 80% of claims.")
    if sum(audit.get("missed", {}).values()) > 2:
        reasons.append("The judge missed more than 2 claims in the 10 audited answers.")
    return reasons


# Pairs from the data


def _connect() -> Any:
    from premove_ml.blunder_labels import connect

    return connect(OUT_DIR / "tmp-spill")


def position_key(fen: str) -> str:
    """A position without its move counters: board, side to move, castling, en passant."""
    return " ".join(fen.split()[:4])


def pick_pairs(
    candidates: Sequence[Pair], quotas: Mapping[tuple[str, str], int], used: set[str]
) -> list[Pair]:
    """The first pairs in candidate order that fill each (source, label) quota.

    A pair whose position is in `used`, or repeats an earlier pick, is skipped.

    Raises:
        ValueError: The candidates fill a quota only partly.
    """
    taken: dict[tuple[str, str], int] = {}
    seen = set(used)
    out = []
    for pair in candidates:
        group, key = (pair.source, pair.label), position_key(pair.fen)
        if key in seen or taken.get(group, 0) >= quotas.get(group, 0):
            continue
        seen.add(key)
        taken[group] = taken.get(group, 0) + 1
        out.append(pair)
    short = [f"{s}/{lb}" for (s, lb), n in quotas.items() if taken.get((s, lb), 0) < n]
    if short:
        raise ValueError(f"Too few candidate pairs for {', '.join(short)}.")
    return out


def build_pairs(
    split: str,
    data_dir: Path = DATA_DIR,
    month: str = MONTH,
    used: set[str] | None = None,
    window: int = 1,
    sizes: tuple[int, int] | None = None,
    source: str | None = None,
) -> list[Pair]:
    """The fixed pairs of a split, by md5 order. Puzzles first, then dump positions.

    Args:
        split: The split.
        data_dir: The data folder.
        month: The dump month.
        used: Positions (`position_key`) to skip. Pairs v2 skips every v1 position.
        window: Candidates read per quota slot. Pairs v1 used 1. A skip needs more.
        sizes: Puzzle and dump pairs. Default `SIZES[split]`.
        source: The data split to read. Default `split`. The v3 calibration set reads the
            validation sources.
    """
    n_puzzle, n_dump = sizes or SIZES[split]
    split = source or split
    con = _connect()
    try:
        puzzles = con.execute(
            f"""SELECT PuzzleId, FEN, Moves FROM read_parquet('{(data_dir / "puzzles" / "puzzles.parquet").as_posix()}')
                WHERE split = ? ORDER BY md5(PuzzleId) LIMIT ?""",
            [split, n_puzzle * window],
        ).fetchall()
        labels = (data_dir / "blunder" / "labels-v1" / month / f"{split}.parquet").as_posix()
        lines = (data_dir / "think" / "lines-v1" / month / split / "*.parquet").as_posix()
        dump = (data_dir / "dumps" / "positions-v1" / month / "shard-*.parquet").as_posix()
        con.execute(
            f"""CREATE TEMP TABLE pick AS
                SELECT game_id, ply, blunder FROM (
                    SELECT *, row_number() OVER (PARTITION BY blunder
                        ORDER BY md5(game_id || ':' || ply)) AS k
                    FROM read_parquet('{labels}')) WHERE k <= ?""",
            [n_dump // 2 * window],
        )
        dumped = con.execute(
            f"""SELECT p.game_id, p.ply, p.blunder, l.fen_before, d.uci
                FROM pick p
                JOIN read_parquet('{lines}') l USING (game_id, ply)
                JOIN (SELECT game_id, ply, uci FROM read_parquet('{dump}')
                      WHERE game_id IN (SELECT game_id FROM pick)) d USING (game_id, ply)
                ORDER BY p.blunder DESC, md5(p.game_id || ':' || p.ply)"""
        ).fetchall()
    finally:
        con.close()
    out = []
    for pid, fen, moves in puzzles:
        pos, move = puzzle_pair(fen, moves)
        out.append(Pair(f"pz:{pid}", "puzzle", "good", pos, move))
    for game_id, ply, blunder, fen, uci in dumped:
        out.append(Pair(f"gm:{game_id}:{ply}", "dump", "blunder" if blunder else "other", fen, uci))
    quotas = {
        ("puzzle", "good"): n_puzzle,
        ("dump", "blunder"): n_dump // 2,
        ("dump", "other"): n_dump // 2,
    }
    return pick_pairs(out, quotas, used or set())


def write_pairs(path: Path, pairs: Sequence[Pair]) -> None:
    """Write a pairs file, one JSON line per pair, LF endings."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(asdict(p)) + "\n" for p in pairs), "utf-8", newline="\n")


def pairs_sha256(path: Path) -> str:
    """The sha256 of a pairs file. The card records it, so a rebuild shows any change."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pairs_path(split: str, out_dir: Path = OUT_DIR, version: str = PAIRS_VERSION) -> Path:
    """The pairs file of a split and pairs version."""
    return out_dir / f"pairs-{version}-{split}.jsonl"


def load_pairs(split: str, out_dir: Path = OUT_DIR, version: str = PAIRS_VERSION) -> list[Pair]:
    """The pairs file of a split. Built once, then read.

    Pairs v2 holds fresh test pairs only: the same rule and sources as v1, with no position
    from the v1 validation or test pairs. Prompt work read v1 errors, so v2 carries the gate.
    Pairs v3 (G2f) skips every v1 and v2 position. Its calibration split reads the validation
    sources, and its 200 test pairs carry the G2f gate. Pairs v4 (G2f3): 200 test pairs with no
    v1, v2 or v3 test position, for the plan check v3 gate.
    """
    if version not in PAIR_SETS:
        raise ValueError(f"Unknown pairs version {version}.")
    if version in ("v2", "v4") and split != "test":
        raise ValueError(f"Pairs {version} exists for the test split only.")
    if version == "v3" and split not in SIZES_V3:
        raise ValueError("Pairs v3 exists for the calibration and test splits only.")
    if version != "v3" and split == "calibration":
        raise ValueError("Only pairs v3 has a calibration split.")
    path = pairs_path(split, out_dir, version)
    if not path.exists():
        if version == "v1":
            pairs = build_pairs(split)
        else:
            used = {
                position_key(p.fen) for s in ("validation", "test") for p in load_pairs(s, out_dir)
            }
            if version == "v4":
                for old in ("v2", "v3"):
                    used |= {position_key(p.fen) for p in load_pairs("test", out_dir, old)}
                pairs = build_pairs(split, used=used, window=6, sizes=SIZES_V3[split], source=split)
            elif version == "v3":
                used |= {position_key(p.fen) for p in load_pairs("test", out_dir, "v2")}
                source = "validation" if split == "calibration" else "test"
                pairs = build_pairs(
                    split, used=used, window=4, sizes=SIZES_V3[split], source=source
                )
            else:
                pairs = build_pairs(split, used=used, window=4)
        write_pairs(path, pairs)
    return [Pair(**json.loads(line)) for line in path.read_text("utf-8").splitlines()]


def file_stem(split: str, pairs: str, arms: str = "all") -> str:
    """The name part of the results, run, summary and audit files of one run.

    Pairs v1 keeps the E7 names. Other pairs versions add their name. A template or plan
    run ends in `-template` or `-plan`, so it never overwrites a full run.
    """
    stem = f"{PROMPTS_VERSION}-{split}"
    stem = stem if pairs == "v1" else f"{stem}-pairs-{pairs}"
    return stem if arms == "all" else f"{stem}-{arms}"


# Dry run


class FakeLlm:
    """A stand-in LLM for dry runs and tests. No network, no key.

    Raw answers name a bishop on d4, which no fixture position has. The grounded answer
    repeats the facts with their ids. The judge finds `piece_on` and `check` claims by regex,
    and an `attacks` reason claim in each `attacks` fact.
    """

    def __init__(self) -> None:
        """Start with zero calls."""
        self.live = self.cached = 0

    def chat(self, model: str, prompt: str) -> str:
        """Answer by prompt kind: judge, grounded, or raw."""
        self.live += 1
        if "Sentences:" in prompt:
            claims = []
            body = prompt.split("Sentences:", 1)[1]
            for line in body.strip().splitlines():
                n, _, text = line.partition(": ")
                for piece, square in re.findall(
                    r"(pawn|knight|bishop|rook|queen|king) on ([a-h][1-8])", text
                ):
                    claims.append(
                        {"sentence": int(n), "type": "piece_on", "piece": piece, "square": square}
                    )
                if "gives check" in text or "checkmate" in text:
                    claims.append({"sentence": int(n), "type": "check"})
                for square, target in re.findall(
                    r"on ([a-h][1-8]) attacks \S+ \w+ on ([a-h][1-8])", text
                ):
                    claims.append(
                        {
                            "sentence": int(n),
                            "type": "attacks",
                            "square": square,
                            "target": target,
                            "reason": True,
                        }
                    )
            return json.dumps({"claims": claims})
        if '{"sentences"' in prompt:
            listing = prompt.split("Facts:", 1)[1].strip().splitlines()
            rows = [x.partition(": ") for x in listing]
            return json.dumps(
                {"sentences": [{"text": t, "facts": [i.split()[0]]} for i, _, t in rows]}
            )
        if "Facts:" in prompt:
            listing = prompt.split("Facts:", 1)[1].strip().splitlines()
            return " ".join(
                f"{t.rstrip('.')} [{i}]." for i, _, t in (x.partition(": ") for x in listing)
            )
        return "The bishop on d4 controls the long diagonal. This move is strong."


# Hand audit


def _url(fen: str) -> str:
    return "https://lichess.org/analysis/" + fen.replace(" ", "_")


def write_audit(
    rows: Sequence[Mapping[str, Any]], out_dir: Path, seed: int = 7
) -> tuple[Path, Path]:
    """Two blind CSV files for Shrish: 30 judged claims, and 10 answers for completeness.

    Rows are grouped by position, so each board is set up once. The judge's verdicts go to a
    separate key file, so the audit stays blind.
    """
    rng = random.Random(seed)
    pool = [
        (r, a, c)
        for r in rows
        for a in JUDGED_ARMS
        for c in r["arms"][a]["claims"]
        if c["verdict"] != "unverifiable"
    ]
    picked = rng.sample(pool, min(30, len(pool)))
    # Group by position, so Shrish sets up each board once. The order shows no verdict.
    position = {r["pair_id"]: i for i, r in enumerate(rows, 1)}
    picked.sort(
        key=lambda p: (position[p[0]["pair_id"]], JUDGED_ARMS.index(p[1]), p[2]["sentence"])
    )
    claims_csv, answers_csv = out_dir / "audit-claims.csv", out_dir / "audit-completeness.csv"
    key = []
    with claims_csv.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(
            ["audit_id", "position", "analysis_url", "move", "sentence", "claim", "your_verdict"]
        )
        for n, (r, a, c) in enumerate(picked, 1):
            board = chess.Board(r["fen"])
            sentence = (
                r["arms"][a]["sentences"][c["sentence"] - 1]
                if 0 < c["sentence"] <= len(r["arms"][a]["sentences"])
                else ""
            )
            claim = json.dumps({"type": c["type"], **c["fields"]})
            w.writerow(
                [
                    n,
                    position[r["pair_id"]],
                    _url(r["fen"]),
                    board.san(chess.Move.from_uci(r["move_uci"])),
                    sentence,
                    claim,
                    "",
                ]
            )
            key.append({"audit_id": n, "arm": a, "verdict": c["verdict"]})
    answers = [(r, "raw") for r in rng.sample(list(rows), min(5, len(rows)))]
    answers += [(r, "grounded_pre") for r in rng.sample(list(rows), min(5, len(rows)))]
    answers.sort(key=lambda p: position[p[0]["pair_id"]])
    with answers_csv.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(
            ["answer_id", "arm", "analysis_url", "move", "sentences", "claims", "missed_claims"]
        )
        for n, (r, a) in enumerate(answers, 1):
            board = chess.Board(r["fen"])
            arm = r["arms"][a]
            sentences = " | ".join(f"{i}: {s}" for i, s in enumerate(arm["sentences"], 1))
            claims = " | ".join(
                json.dumps({"sentence": c["sentence"], "type": c["type"], **c["fields"]})
                for c in arm["claims"]
            )
            w.writerow(
                [
                    n,
                    a,
                    _url(r["fen"]),
                    board.san(chess.Move.from_uci(r["move_uci"])),
                    sentences,
                    claims,
                    "",
                ]
            )
    (out_dir / "audit-key.json").write_text(json.dumps(key, indent=1) + "\n", "utf-8", newline="\n")
    return claims_csv, answers_csv


def read_audit(out_dir: Path) -> dict[str, Any]:
    """Agreement with the judge and missed claims per arm, from the filled CSV files."""
    key = {k["audit_id"]: k for k in json.loads((out_dir / "audit-key.json").read_text("utf-8"))}
    marked = agree = 0
    with (out_dir / "audit-claims.csv").open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            mine = row["your_verdict"].strip().lower()
            if mine in ("correct", "incorrect"):
                marked += 1
                agree += mine == key[int(row["audit_id"])]["verdict"]
    missed: dict[str, int] = {}
    answers = 0
    with (out_dir / "audit-completeness.csv").open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if row["missed_claims"].strip():
                answers += 1
                missed[row["arm"]] = missed.get(row["arm"], 0) + int(row["missed_claims"])
    return {
        "claims_marked": marked,
        "agreement": agree / marked if marked else None,
        "answers_checked": answers,
        "missed": missed,
    }


# CLI


def _read_rows(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise SystemExit(f"{path.name} is missing. Run the run command first.")
    return [json.loads(line) for line in path.read_text("utf-8").splitlines()]


def _pct(value: float | None) -> str:
    return "-" if value is None else f"{100 * value:.1f}%"


def _print_summary(summary: Mapping[str, Any], manifest: Mapping[str, Any] | None) -> None:
    print(f"pairs: {summary['pairs']}")
    print(
        "arm            error   95% interval    verifiable/answer  unverifiable  theme err"
        "  reason err  fallback  dropped  parse fails"
    )
    for a, s in summary["arms"].items():
        low, high = s["interval"] or (None, None)
        vpa = "-" if s["verifiable_per_answer"] is None else f"{s['verifiable_per_answer']:.2f}"
        print(
            f"{a:<14} {_pct(s['error_rate']):>6}  {_pct(low):>6} - {_pct(high):<6}  {vpa:>17}  "
            f"{_pct(s['unverifiable_share']):>12}  {_pct(s['theme_error_rate']):>9}  "
            f"{_pct(s['reason_error_rate']):>10}  {_pct(s['fallback_share']):>8}  "
            f"{_pct(s['dropped_sentence_share']):>7}  {s['parse_failures']:>11}"
        )
    for a, s in summary["arms"].items():
        print(
            f"{a}: writer error {_pct(s['writer_error_rate'])}, "
            f"engine disagreements {s['engine_disagreement']} (the gate uses error)"
        )
    diff = summary["diff_interval"]
    print(f"raw minus grounded_pre, 95% interval in points: {diff}")
    print(f"invalid judge JSON: {_pct(summary['invalid_json_share'])}")
    if manifest:
        print(
            f"live calls: {manifest['live_calls_total']}, models: {manifest['gen_model']} / {manifest['judge_model']}"
        )


def _log_mlflow(
    summary: Mapping[str, Any], manifest: Mapping[str, Any], split: str, pairs: str
) -> str:
    import mlflow

    from premove_ml.tracking import start_run

    with start_run("coach-eval", MLRUNS_DIR) as active:
        mlflow.log_params(
            {
                "split": split,
                "prompts_version": PROMPTS_VERSION,
                "pairs_version": pairs,
                "pairs_sha256": manifest.get("pairs_sha256"),
                "gen_model": manifest.get("gen_model"),
                "judge_model": manifest.get("judge_model"),
                "facts_nodes": manifest.get("facts_nodes"),
                "verify_nodes": manifest.get("verify_nodes"),
                "deep_nodes": manifest.get("deep_nodes"),
                "arms": manifest.get("arms", "all"),
                "cloud": manifest.get("cloud"),
            }
        )
        metrics = {
            "pairs": float(summary["pairs"]),
            "live_calls": float(manifest.get("live_calls_total", 0)),
        }
        for a, s in summary["arms"].items():
            for k in (
                "error_rate",
                "verifiable_per_answer",
                "unverifiable_share",
                "reason_error_rate",
                "fallback_share",
                "dropped_sentence_share",
            ):
                if s[k] is not None:
                    metrics[f"{a}_{k}"] = float(s[k])
        mlflow.log_metrics(metrics)
        return str(active.info.run_id)


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="premove_ml.coach_eval", description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("models", help="List the model ids the key can use.")
    for name in ("pairs", "run", "score", "audit", "audit-score"):
        s = sub.add_parser(name)
        s.add_argument("--split", choices=sorted(SIZES), default="validation")
        s.add_argument(
            "--pairs",
            choices=PAIR_SETS,
            default=PAIRS_VERSION,
            help="Pairs version. v2: test only.",
        )
        if name in ("run", "score"):
            s.add_argument(
                "--arms",
                choices=RUN_ARMS,
                default="all",
                help="template: judge only the template arm, with no generation calls.",
            )
        if name == "run":
            s.add_argument("--limit", type=int, default=None)
            s.add_argument("--max-calls", type=int, default=None)
            s.add_argument("--max-tokens", type=int, default=None, help="Per model, this run.")
            s.add_argument(
                "--min-interval", type=float, default=6.0, help="Seconds between live calls."
            )
            s.add_argument("--dry-run", action="store_true", help="Fake LLM, no key, real engine.")
            s.add_argument(
                "--facts-nodes",
                type=int,
                default=FACTS_NODES,
                help="Nodes per facts search. Lower it only for a quick laptop check.",
            )
            s.add_argument(
                "--deep-nodes",
                type=int,
                default=DEEP_NODES,
                help="Nodes of the second facts depth. 0 trusts one depth.",
            )
            s.add_argument(
                "--no-cloud", action="store_true", help="Skip the Lichess eval DB lookup."
            )
            s.add_argument(
                "--no-tablebase", action="store_true", help="Skip the Lichess tablebase."
            )
    return p.parse_args(argv)


def _cmd_run(args: argparse.Namespace) -> int:
    from premove_ml.think_lines import open_engine
    from premove_ml.tracking import git_commit

    pairs = load_pairs(args.split, version=args.pairs)[: args.limit]
    stem = file_stem(args.split, args.pairs, args.arms)
    llm: Llm
    if args.dry_run:
        config = Config("https://dry.run/", "dry-run", "fake-gen", "fake-judge")
        llm = FakeLlm()
        out = OUT_DIR / f"results-dry-{stem}.jsonl"
    else:
        config = load_config(os.environ)
        llm = LlmClient(
            config, OUT_DIR / "cache", max_calls=args.max_calls, min_interval=args.min_interval
        )
        out = OUT_DIR / f"results-{stem}.jsonl"
    start = time.monotonic()
    facts_engine, verify_engine = open_engine(), open_engine()
    deep_engine = open_engine() if args.deep_nodes else None
    deep: Oracle | None = None
    cloud: CloudEvalOracle | None = None
    if deep_engine is not None:
        deep = EngineOracle(deep_engine, args.deep_nodes)
        if not args.no_cloud:
            deep = cloud = CloudEvalOracle(deep, OUT_DIR / "cache" / "cloud-eval.json")
    table = None if args.no_tablebase else LichessTablebase(OUT_DIR / "cache" / "tablebase.json")
    status = 0
    try:
        done = run(
            pairs,
            llm,
            config,
            EngineOracle(facts_engine, args.facts_nodes),
            EngineOracle(verify_engine, args.facts_nodes * VERIFY_FACTOR),
            out,
            max_tokens=args.max_tokens,
            deep_oracle=deep,
            arms=args.arms,
            tablebase=table,
        )
    except (BudgetError, CallCapError, LlmError) as err:
        print(err, file=sys.stderr)
        done, status = len(_read_rows(out)), 2
    finally:
        facts_engine.quit()
        verify_engine.quit()
        if deep_engine is not None:
            deep_engine.quit()
    manifest_path = out.with_name(out.stem.replace("results", "run") + ".json")
    previous = json.loads(manifest_path.read_text("utf-8")) if manifest_path.exists() else {}
    manifest = {
        "split": args.split,
        "pairs_version": args.pairs,
        "pairs_sha256": pairs_sha256(pairs_path(args.split, version=args.pairs)),
        "pairs": len(pairs),
        "done": done,
        "live_calls_total": previous.get("live_calls_total", 0) + (0 if args.dry_run else llm.live),
        "cached_calls_last_run": llm.cached,
        "tokens_last_run": dict(getattr(llm, "tokens", {})),
        "tokens_total": {
            m: previous.get("tokens_total", {}).get(m, 0) + n
            for m, n in getattr(llm, "tokens", {}).items()
        }
        | {
            m: n
            for m, n in previous.get("tokens_total", {}).items()
            if m not in getattr(llm, "tokens", {})
        },
        "gen_model": config.gen_model,
        "judge_model": config.judge_model,
        "prompts_version": PROMPTS_VERSION,
        "facts_nodes": args.facts_nodes,
        "verify_nodes": args.facts_nodes * VERIFY_FACTOR,
        "deep_nodes": args.deep_nodes,
        "arms": args.arms,
        "cloud": cloud is not None,
        "cloud_hit_rates": cloud.hit_rates() if cloud is not None else None,
        "tablebase_positions": None if table is None else table.asked,
        "commit": git_commit(),
        "seconds_last_run": round(time.monotonic() - start, 1),
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", "utf-8", newline="\n")
    print(
        f"{done} of {len(pairs)} pairs done. Live calls this run: {llm.live}, cached: {llm.cached}."
    )
    return status


def main(argv: Sequence[str] | None = None) -> int:
    """Run one command. Returns the exit code."""
    args = _parse_args(argv)
    if args.command == "models":
        config = load_config(os.environ, need_models=False)
        for model in LlmClient(config, OUT_DIR / "cache").models():
            print(model)
        return 0
    if args.command == "pairs":
        pairs = load_pairs(args.split, version=args.pairs)
        counts: dict[str, int] = {}
        for p in pairs:
            counts[f"{p.source}/{p.label}"] = counts.get(f"{p.source}/{p.label}", 0) + 1
        print(f"{len(pairs)} pairs: {counts}")
        print(f"sha256: {pairs_sha256(pairs_path(args.split, version=args.pairs))}")
        return 0
    if args.command == "run":
        return _cmd_run(args)
    stem = file_stem(args.split, args.pairs, getattr(args, "arms", "all"))
    results = OUT_DIR / f"results-{stem}.jsonl"
    # Each run keeps its own audit folder, so a new audit never overwrites a filled one.
    audit_dir = OUT_DIR / f"audit-{stem}"
    if args.command == "score":
        rows = _read_rows(results)
        summary = score(rows)
        manifest_path = OUT_DIR / f"run-{stem}.json"
        manifest = json.loads(manifest_path.read_text("utf-8")) if manifest_path.exists() else {}
        summary["mlflow_run_id"] = _log_mlflow(summary, manifest, args.split, args.pairs)
        (OUT_DIR / f"summary-{stem}.json").write_text(
            json.dumps(summary, indent=2) + "\n", "utf-8", newline="\n"
        )
        _print_summary(summary, manifest)
        print(f"MLflow run: {summary['mlflow_run_id']}")
        return 0
    if args.command == "audit":
        audit_dir.mkdir(parents=True, exist_ok=True)
        claims_csv, answers_csv = write_audit(_read_rows(results), audit_dir)
        print(f"Fill your_verdict in {claims_csv} and missed_claims in {answers_csv}.")
        return 0
    audit = read_audit(audit_dir)
    summary_path = OUT_DIR / f"summary-{stem}.json"
    summary = json.loads(summary_path.read_text("utf-8"))
    (OUT_DIR / f"audit-{stem}.json").write_text(
        json.dumps(audit, indent=2) + "\n", "utf-8", newline="\n"
    )
    print(json.dumps(audit))
    reasons = noise_test(summary, audit)
    print(
        "Noise test: pass." if not reasons else "Noise test: too noisy.\n- " + "\n- ".join(reasons)
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
