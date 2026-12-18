"""The four-way coach test (research c13): template, plan, tools and proof on one fixed set.

- template and plan are the arms of `coach_eval`.
- tools: the same small LLM may ask the engine up to `MAX_CALLS` questions, then writes freely.
- proof: the grade and one reason as templates, then a board proof. No LLM.

A proof is checked by code: legal moves only, and each number is an engine eval. Its two
sentences are template sentences, so they reuse the judge's verdicts on the template arm.

Usage:
    uv run --package premove-ml python -m premove_ml.coach_bakeoff run --dry-run --limit 3
    uv run --package premove-ml python -m premove_ml.coach_bakeoff score
"""

import argparse
import json
import os
import re
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import chess

from premove_chess.coach_check import split_sentences
from premove_chess.coach_facts import EngineOracle, Fact, Oracle, evaluate, san_line
from premove_chess.coach_plan import SLOT_KINDS, answer_plan
from premove_chess.win_chance import win_chance
from premove_ml.coach_eval import (
    DEEP_NODES,
    FACTS_NODES,
    OUT_DIR,
    PROMPTS_VERSION,
    VERIFY_FACTOR,
    BudgetError,
    FakeLlm,
    Llm,
    Pair,
    _judge,
    evaluate_pair,
    score,
)
from premove_ml.coach_llm import CallCapError, Config, LlmClient, LlmError, load_config
from premove_ml.paths import DATA_DIR

ARMS = ("template", "plan", "tools", "proof")
MAX_CALLS = 4
"""Tool calls the tools arm may make per answer."""
PLIES = 5
"""Plies of each line that a proof shows, the first move included."""
AGAINST = ("refutes", "mate", "result", "best")
"""Fact kinds that can say why a bad move fails, best first."""
SET_DIR = DATA_DIR / "coach-bakeoff-v1"

TOOLS_PROMPT = """You are a chess coach. Explain {side}'s move {san} to a club player.
Position before the move (FEN): {fen}

You can ask a chess engine before you answer. Answer with one JSON object and nothing else.
To ask, use one of these:
{{"tool": "facts"}} lists checked facts about {san}.
{{"tool": "best_line"}} gives the best move and its line.
{{"tool": "line_after", "move": "Nf3"}} gives the line after any legal move of {side} in this position.
{{"tool": "threat", "side": "White"}} gives what that side would play if it moved next after {san}.
You may ask {calls} times at most.
To answer, use {{"answer": "..."}} with 2 to 4 short sentences. Say what is wrong or right with {san} and why.
Name concrete pieces, squares and moves. Write plain text, with no markdown and no move numbers."""

_OBJECT = re.compile(r"\{.*\}", re.DOTALL)


def _ask(oracle: Oracle, board: chess.Board, color: chess.Color) -> tuple[int, list[str]]:
    """The win chance of `color` and the best line. `win_chance` alone always answers for White."""
    value, line = evaluate(oracle, board.fen())
    white = win_chance(value, "white" if board.turn == chess.WHITE else "black")
    return round(white if color == chess.WHITE else 100 - white), line


def _side(color: chess.Color) -> str:
    return "White" if color == chess.WHITE else "Black"


# Tools arm


def use_tool(call: Mapping[str, Any], pair: Pair, found: Sequence[Fact], oracle: Oracle) -> str:
    """The engine's answer to one tool call, as text. A bad call gets a plain error."""
    board = chess.Board(pair.fen)
    mover = board.turn
    match call.get("tool"):
        case "facts":
            return "\n".join(f.text for f in found)
        case "best_line":
            chance, best = _ask(oracle, board, mover)
            line = " ".join(san_line(board, best[:PLIES]))
            return f"Best line: {line}. {_side(mover)}'s win chance is {chance}%."
        case "line_after":
            try:
                move = board.parse_san(str(call.get("move", "")))
            except ValueError:
                return "That is not a legal move in this position."
            san = board.san(move)
            board.push(move)
            chance, reply = _ask(oracle, board, mover)
            line = " ".join([san, *san_line(board, reply[: PLIES - 1])])
            return f"Line: {line}. {_side(mover)}'s win chance is {chance}%."
        case "threat":
            color = str(call.get("side", "")).lower() == "white"
            board.push_uci(pair.move_uci)
            if board.turn != color:
                if board.is_check():
                    return f"{_side(board.turn)} is in check, so {_side(color)} cannot move next."
                board.push(chess.Move.null())
            chance, best = _ask(oracle, board, color)
            line = " ".join(san_line(board, best[:3]))
            return f"{_side(color)} would play {line}. Win chance then: {chance}%."
    return "There is no such tool."


def tools_answer(
    pair: Pair, found: Sequence[Fact], chat: Callable[[str], str], oracle: Oracle
) -> dict[str, Any]:
    """The tools arm's text and its calls. A reply that is no JSON object counts as the answer."""
    board = chess.Board(pair.fen)
    prompt = TOOLS_PROMPT.format(
        side=_side(board.turn),
        san=board.san(chess.Move.from_uci(pair.move_uci)),
        fen=pair.fen,
        calls=MAX_CALLS,
    )
    calls: list[dict[str, Any]] = []
    while True:
        last = len(calls) == MAX_CALLS
        reply = chat(prompt + ("\n\nNo questions are left. Answer now." if last else ""))
        match = _OBJECT.search(reply)
        try:
            data = json.loads(match.group()) if match else None
        except ValueError:
            data = None
        if not isinstance(data, dict):
            return {"text": reply.strip(), "calls": calls, "format_ok": False}
        if "answer" in data or last:
            ok = "answer" in data
            return {"text": str(data.get("answer", "")).strip(), "calls": calls, "format_ok": ok}
        result = use_tool(data, pair, found, oracle)
        calls.append({"call": data, "result": result})
        prompt += f"\n\nYou asked: {json.dumps(data)}\nEngine: {result}"


# Proof arm


@dataclass(frozen=True)
class Proof:
    """What the board shows: the kind, its text, and the moves or square behind it."""

    kind: str
    text: str
    data: Mapping[str, Any]


def _pawns(cp: int) -> str:
    return "10 pawns or more" if cp >= 1_000 else f"{cp / 100:.1f} pawns"


def piece_proof(row: Mapping[str, Any]) -> Proof | None:
    """The remove-a-piece proof from `coach_demos`, when it found a piece to show."""
    square = row["key_piece"]
    if square is None:
        return None
    board = chess.Board(row["fen"])
    piece = board.piece_at(chess.parse_square(square))
    if piece is None:
        raise ValueError("no piece on the shown square")
    san = board.san(chess.Move.from_uci(row["played"]))
    loss = next(p["loss"] for p in row["probes"] if p["square"] == square)
    name = f"{_side(piece.color)}'s {chess.piece_name(piece.piece_type)} on {square}"
    text = (
        f"Take {name} off the board and {san} costs only {_pawns(loss)}. "
        f"With it there, {san} costs {_pawns(row['loss_cp'])}."
    )
    return Proof("piece", text, {"square": square, "loss": loss, "real_loss": row["loss_cp"]})


def lines_proof(fen: str, played: str, oracle: Oracle) -> Proof | None:
    """Both futures side by side, each judged where it ends.

    None when the best move is the played one, or when the end of the best line is no better for
    the mover than the end of the played line. Such a proof would argue against itself.
    """
    board = chess.Board(fen)
    best = evaluate(oracle, fen)[1]
    if not best or best[0] == played:
        return None
    after = board.copy(stack=False)
    after.push_uci(played)
    futures = []
    for line in (best[:PLIES], [played, *evaluate(oracle, after.fen())[1][: PLIES - 1]]):
        end, sans = board.copy(stack=False), san_line(board, line)
        for san in sans:
            end.push_san(san)
        futures.append((sans, _ask(oracle, end, board.turn)[0]))
    (good, high), (bad, low) = futures
    if high <= low:
        return None
    side = _side(board.turn)
    text = (
        f"Play it out: {' '.join(bad)} leaves {side} with a {low}% win chance. "
        f"{' '.join(good)} leaves {side} with {high}%."
    )
    return Proof("lines", text, {"best": good, "played": bad, "best_end": high, "played_end": low})


def top_facts(pair: Pair, found: Sequence[Fact]) -> list[Fact]:
    """The grade and one reason.

    A bad move gets a reason that speaks against it, else the best move. The answer plan ranks by
    stake only, so it can praise a blunder: "b5 attacks the knight". A move without a sure grade
    counts as bad here, because the set holds mistakes. A good move gets the plan's top reason.
    """
    kinds = {f.kind: f for f in reversed(found)}
    grade = [kinds["quality"]] if "quality" in kinds else []
    if not grade or " is a good move" not in grade[0].text:
        return [*grade, *(kinds[k] for k in AGAINST if k in kinds)][:2]
    after = chess.Board(pair.fen)
    after.push_uci(pair.move_uci)
    plan = answer_plan(found, after).facts
    return [*grade, *(f for f in plan if f.kind not in SLOT_KINDS)][:2]


def proof_arm(
    pair: Pair,
    row: Mapping[str, Any],
    found: Sequence[Fact],
    template: Mapping[str, Any],
    o: Oracle,
) -> dict[str, Any]:
    """The proof arm. Its claims are the template arm's claims on the same sentences."""
    said = top_facts(pair, found)
    proof = piece_proof(row) or lines_proof(pair.fen, pair.move_uci, o)
    at = {found.index(f) + 1: i for i, f in enumerate(said, 1)}
    claims = [
        c | {"sentence": at[c["sentence"]]} for c in template["claims"] if c["sentence"] in at
    ]
    return {
        "text": " ".join([f.text for f in said] + ([proof.text] if proof else [])),
        "sentences": [f.text for f in said],
        "parse_ok": template["parse_ok"],
        "claims": claims,
        "proof": {"kind": proof.kind, "text": proof.text, **proof.data} if proof else None,
    }


# Run


def evaluate_row(
    row: Mapping[str, Any], llm: Llm, config: Config, near: Oracle, deep: Oracle, verify: Oracle
) -> dict[str, Any]:
    """All four arms of one position, judged."""
    group = "quiet" if row["quiet"] else "other"
    pair = Pair(f"{row['game_id']}:{row['ply']}", "bakeoff", group, row["fen"], row["played"])
    out = evaluate_pair(pair, llm, config, near, verify, deep, arms="plan")
    found = [Fact(**f) for f in out["facts"]]
    tools = tools_answer(pair, found, lambda p: llm.chat(config.gen_model, p), deep)
    tools |= _judge(llm, config, pair, split_sentences(tools["text"]), verify)
    out["arms"] |= {
        "tools": tools,
        "proof": proof_arm(pair, row, found, out["arms"]["template"], deep),
    }
    return out


def run(
    rows: Sequence[Mapping[str, Any]],
    out: Path,
    one: Callable[[Mapping[str, Any]], dict[str, Any]],
    tokens: Mapping[str, int],
    max_tokens: int | None = None,
) -> int:
    """Evaluate the rows that are not in `out` yet. Each finished row is written at once.

    Raises:
        BudgetError: The next row could pass `max_tokens` for one model.
    """
    done = {r["pair_id"] for r in read_rows(out)}
    worst = finished = 0
    out.parent.mkdir(parents=True, exist_ok=True)
    for row in rows:
        if f"{row['game_id']}:{row['ply']}" in done:
            continue
        used = dict(tokens)
        if max_tokens is not None and any(n + worst > max_tokens for n in used.values()):
            raise BudgetError(f"Token budget {max_tokens} reached. Rerun later.")
        result = one(row)
        with out.open("a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(result, ensure_ascii=False) + "\n")
        finished += 1
        worst = max([worst, *(n - used.get(m, 0) for m, n in tokens.items())])
    return finished


def read_rows(path: Path) -> list[dict[str, Any]]:
    """The rows of a JSON lines file, or none when it does not exist."""
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text("utf-8").splitlines()]


def in_turn(rows: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """Quiet and other rows in turn, so a half-finished run covers both groups."""
    groups = [[r for r in rows if bool(r["quiet"]) == q] for q in (True, False)]
    return [r for pair in zip(*groups, strict=True) for r in pair]


def _cmd_run(args: argparse.Namespace) -> int:
    from premove_ml.think_lines import open_engine

    llm: LlmClient | FakeLlm
    if args.dry_run:
        config, llm = Config("https://dry.run/", "dry-run", "fake-gen", "fake-judge"), FakeLlm()
    else:
        config = load_config(os.environ)
        llm = LlmClient(config, OUT_DIR / "cache", min_interval=6.0)
    out = SET_DIR / f"{'dry' if args.dry_run else 'answers'}-{PROMPTS_VERSION}.jsonl"
    engines = [open_engine() for _ in range(3)]
    nodes = (FACTS_NODES, DEEP_NODES, FACTS_NODES * VERIFY_FACTOR)
    near, deep, verify = (EngineOracle(e, n) for e, n in zip(engines, nodes, strict=True))
    status = finished = 0
    try:
        finished = run(
            in_turn(read_rows(SET_DIR / "remove-a-piece.jsonl"))[: args.limit],
            out,
            lambda row: evaluate_row(row, llm, config, near, deep, verify),
            getattr(llm, "tokens", {}),
            args.max_tokens,
        )
    except (BudgetError, CallCapError, LlmError) as err:
        print(err, file=sys.stderr)
        status = 2
    finally:
        for engine in engines:
            engine.quit()
    print(
        f"{finished} new rows, {len(read_rows(out))} in all. Tokens: {getattr(llm, 'tokens', {})}"
    )
    return status


def summary(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """False claim rates per arm, per group, and what each proof showed."""
    out: dict[str, Any] = {}
    for name in ("all", "quiet", "other"):
        part = [r for r in rows if name in ("all", r["label"])]
        proofs = [(r["arms"]["proof"]["proof"] or {"kind": "none"})["kind"] for r in part]
        out[name] = {
            "rows": len(part),
            "proofs": {k: proofs.count(k) for k in ("piece", "lines", "none")},
            "arms": {
                a: {k: v[k] for k in ("error_rate", "interval", "correct", "incorrect")}
                for a, v in score(part, names=ARMS)["arms"].items()
            },
        }
    return out


def main(argv: Sequence[str] | None = None) -> int:
    """Run the arms or score the answers so far."""
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("command", choices=("run", "score"))
    p.add_argument("--limit", type=int)
    p.add_argument("--max-tokens", type=int, help="Per model, this run.")
    p.add_argument("--dry-run", action="store_true", help="Fake LLM, no key, real engine.")
    args = p.parse_args(argv)
    if args.command == "run":
        return _cmd_run(args)
    name = "dry" if args.dry_run else "answers"
    print(json.dumps(summary(read_rows(SET_DIR / f"{name}-{PROMPTS_VERSION}.jsonl")), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
