"""The bake-off arms with a scripted LLM and a fixed engine."""

import json
from pathlib import Path
from typing import Any

import chess
import pytest

from premove_chess import Cp
from premove_chess.coach_facts import Analysis, DictOracle, Fact, facts
from premove_ml import coach_bakeoff as cb
from premove_ml.coach_eval import BudgetError, Pair

START = chess.STARTING_FEN
PAIR = Pair("g:0", "bakeoff", "quiet", START, "f2f3")
FACTS = [Fact("F1", "move", "White plays f3.")]


def after(*moves: str) -> str:
    board = chess.Board()
    for m in moves:
        board.push_uci(m)
    return board.fen()


class Flat:
    """Every position is level, with a fixed line where it is legal."""

    def analyse(self, fen: str) -> Analysis:
        line = ["e2e4"] if chess.Board(fen).turn else ["e7e5"]
        return Cp(0), line


def scripted(*replies: str) -> Any:
    prompts: list[str] = []
    left = list(replies)

    def chat(prompt: str) -> str:
        prompts.append(prompt)
        return left.pop(0)

    chat.prompts = prompts  # type: ignore[attr-defined]
    return chat


def test_tools_arm_asks_then_answers() -> None:
    chat = scripted('{"tool": "best_line"}', '```json\n{"answer": "f3 weakens the king."}\n```')
    got = cb.tools_answer(PAIR, FACTS, chat, Flat())
    assert got["text"] == "f3 weakens the king."
    assert got["format_ok"]
    assert [c["call"]["tool"] for c in got["calls"]] == ["best_line"]
    assert "Engine: Best line: e4. White's win chance is 50%." in chat.prompts[1]


def test_tools_arm_stops_at_the_call_limit() -> None:
    chat = scripted(*['{"tool": "facts"}'] * (cb.MAX_CALLS + 1))
    got = cb.tools_answer(PAIR, FACTS, chat, Flat())
    assert len(got["calls"]) == cb.MAX_CALLS
    assert chat.prompts[-1].endswith("Answer now.")
    assert not got["format_ok"]


def test_a_reply_without_json_is_the_answer() -> None:
    got = cb.tools_answer(PAIR, FACTS, scripted("f3 is slow."), Flat())
    assert (got["text"], got["format_ok"]) == ("f3 is slow.", False)


@pytest.mark.parametrize(
    ("call", "text"),
    [
        ({"tool": "facts"}, "White plays f3."),
        ({"tool": "line_after", "move": "Nf3"}, "Line: Nf3 e5. White's win chance is 50%."),
        ({"tool": "line_after", "move": "Nf6"}, "That is not a legal move in this position."),
        ({"tool": "threat", "side": "White"}, "White would play e4. Win chance then: 50%."),
        ({"tool": "threat", "side": "Black"}, "Black would play e5. Win chance then: 50%."),
        ({"tool": "search"}, "There is no such tool."),
    ],
)
def test_tools(call: dict[str, str], text: str) -> None:
    assert cb.use_tool(call, PAIR, FACTS, Flat()) == text


def test_piece_proof_names_the_piece_and_both_costs() -> None:
    row = {
        "fen": "7k/5R1p/p5p1/1p1Bbb2/8/5NPP/P4P1K/2r5 b - - 0 28",
        "played": "c1c2",
        "key_piece": "f3",
        "loss_cp": 342,
        "probes": [{"square": "f3", "best": 10, "loss": 20}],
    }
    proof = cb.piece_proof(row)
    assert proof is not None
    assert proof.text == (
        "Take White's knight on f3 off the board and Rc2 costs only 0.2 pawns. "
        "With it there, Rc2 costs 3.4 pawns."
    )
    assert cb.piece_proof(row | {"key_piece": None}) is None


def lines(end_best: int) -> DictOracle:
    return DictOracle(
        {
            START: (Cp(30), ["e2e4", "e7e5"]),
            after("f2f3"): (Cp(-60), ["e7e5"]),
            after("e2e4", "e7e5"): (Cp(end_best), []),
            after("f2f3", "e7e5"): (Cp(-60), []),
            after("e2e4"): (Cp(30), ["e7e5"]),
        },
        {(START, "e2e4"): (Cp(0), [])},
    )


def test_lines_proof_shows_both_futures() -> None:
    proof = cb.lines_proof(START, "f2f3", lines(30))
    assert proof is not None
    assert proof.data["played"] == ["f3", "e5"]
    assert proof.data["best"] == ["e4", "e5"]
    assert proof.data["best_end"] > 50 > proof.data["played_end"]


def test_lines_proof_is_silent_when_it_would_argue_against_itself() -> None:
    assert cb.lines_proof(START, "f2f3", lines(-90)) is None
    assert cb.lines_proof(START, "e2e4", lines(30)) is None


def test_proof_arm_reuses_the_template_verdicts() -> None:
    oracle = lines(30)
    found = facts(START, "f2f3", oracle)
    said = cb.top_facts(PAIR, found)
    assert said[0].kind == "quality"
    assert len(said) == 2
    claims = [
        {"sentence": i, "type": "other", "verdict": "correct"} for i in range(1, len(found) + 1)
    ]
    template = {"claims": claims, "parse_ok": True}
    row = {"key_piece": None}
    arm = cb.proof_arm(PAIR, row, found, template, oracle)
    assert arm["sentences"] == [f.text for f in said]
    assert sorted(c["sentence"] for c in arm["claims"]) == [1, 2]
    assert arm["proof"]["kind"] == "lines"
    assert arm["text"].endswith(arm["proof"]["text"])


def test_run_resumes_and_keeps_rows_when_the_budget_ends(tmp_path: Path) -> None:
    out, tokens, seen = tmp_path / "a.jsonl", {"m": 0}, []
    rows = [{"game_id": g, "ply": 1} for g in "abc"]

    def one(row: Any) -> dict[str, Any]:
        seen.append(row["game_id"])
        tokens["m"] += 60
        return {"pair_id": f"{row['game_id']}:1"}

    with pytest.raises(BudgetError):
        cb.run(rows, out, one, tokens, max_tokens=130)
    assert seen == ["a", "b"]
    tokens["m"] = 0
    assert cb.run(rows, out, one, tokens, max_tokens=130) == 1
    assert [json.loads(x)["pair_id"] for x in out.read_text().splitlines()] == ["a:1", "b:1", "c:1"]


def test_groups_alternate() -> None:
    rows = [{"quiet": q, "n": i} for i, q in enumerate([True, True, False, False])]
    assert [r["n"] for r in cb.in_turn(rows)] == [0, 2, 1, 3]


def test_a_bad_move_never_gets_praise_as_its_reason() -> None:
    found = [
        Fact("F1", "move", "White plays f3."),
        Fact("F2", "best", "The engine's best move is e4."),
        Fact("F3", "quality", "f3 is a mistake. It costs White 12 points of win chance."),
        Fact("F4", "attacks", "After f3, the pawn attacks.", impact=30.0),
    ]
    assert [f.kind for f in cb.top_facts(PAIR, found)] == ["quality", "best"]
    found.append(Fact("F5", "refutes", "e5 refutes f3."))
    assert [f.kind for f in cb.top_facts(PAIR, found)] == ["quality", "refutes"]
    ungraded = [f for f in found if f.kind != "quality"]
    assert [f.kind for f in cb.top_facts(PAIR, ungraded)] == ["refutes", "best"]


def test_black_numbers_are_black_win_chances() -> None:
    fen = after("e2e4")
    oracle = DictOracle(
        {
            fen: (Cp(30), ["e7e5"]),
            after("e2e4", "f7f6"): (Cp(200), []),
            after("e2e4", "e7e5"): (Cp(30), []),
        }
    )
    proof = cb.lines_proof(fen, "f7f6", oracle)
    assert proof is not None
    assert proof.data["played_end"] == 32
    assert proof.data["best_end"] == 47
    pair = Pair("g:1", "bakeoff", "quiet", fen, "f7f6")
    said = cb.use_tool({"tool": "line_after", "move": "f6"}, pair, FACTS, oracle)
    assert said == "Line: f6. Black's win chance is 32%."
