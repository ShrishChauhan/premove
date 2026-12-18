"""Tests for the answer plan and sentence check v2 (G2d1)."""

import json

import chess

from premove_chess.coach_facts import Fact
from premove_chess.coach_plan import PLAN_PROMPT, Plan, answer_plan, impact, plan_check

# After Nd4 the knight forks the rook on b5 and the queen on f5.
AFTER = chess.Board("4k3/8/8/1r3q2/3N4/8/8/4K3 b - - 1 1")

MOVE = Fact("F1", "move", "White plays Nd4.")
QUALITY = Fact("F2", "quality", "Nd4 is a good move. It costs White 0 points of win chance.")
EVAL = Fact("F3", "eval", "After Nd4, White's win chance is 80%.", impact=60.0)
LINE = Fact("F4", "line", "The engine line after Nd4 is Qe5 Nxb5.")
FORK = Fact(
    "F5",
    "fork",
    "After Nd4, the knight on d4 forks Black's rook on b5 and queen on f5.",
    {"type": "fork", "square": "d4", "targets": ["b5", "f5"], "when": "after"},
)
MATERIAL = Fact("F6", "material", "In that line, White wins 5 pawns of material.", impact=37.0)
DEVELOPS = Fact("F7", "develops", "Nd4 develops the knight from e2.", {"type": "purpose"})
QUIET = Fact("F8", "quiet", "The position is quiet.")
ALL = [MOVE, QUALITY, EVAL, LINE, FORK, MATERIAL, DEVELOPS]


def test_impact_of_relations_is_the_material_at_stake() -> None:
    assert 45 < impact(FORK, AFTER) < 48  # the queen
    assert impact(FORK, AFTER, {"f5": 60.0}) == 60.0
    assert impact(DEVELOPS, AFTER) == 2.0
    assert impact(MATERIAL, AFTER) == 37.0


def test_plan_puts_the_slot_first_and_ranks_by_impact() -> None:
    plan = answer_plan(ALL, AFTER)
    assert [f.id for f in plan.facts] == ["F1", "F2", "F5", "F6"]
    assert not plan.unclear


def test_plan_stops_at_the_share_and_the_cap() -> None:
    small = Fact("F9", "develops", "Nd4 develops the knight.", {"type": "purpose"})
    plan = answer_plan([MOVE, QUALITY, FORK, small], AFTER)  # the fork holds it all
    assert [f.id for f in plan.facts] == ["F1", "F2", "F5"]
    many = [
        Fact(f"F{i}", "attacks", "x", {"type": "attacks", "target": "a1"}) for i in range(10, 16)
    ]
    plan = answer_plan([MOVE, QUALITY, EVAL, *many], AFTER, {"a1": 10.0})
    assert [f.id for f in plan.facts] == ["F1", "F2", "F10", "F11", "F12"]


def test_plan_is_unclear_without_a_reason() -> None:
    plan = answer_plan([MOVE, QUALITY, EVAL, LINE, QUIET], AFTER)
    assert plan.unclear
    assert [f.id for f in plan.facts] == ["F1", "F2", "F3", "F4", "F8"]


def test_a_bad_move_gets_only_the_reasons_against_it() -> None:
    blunder = Fact("F2", "quality", "Nd4 is a blunder.", impact=40.0, against=True)
    loses = Fact("F6", "material", "White loses 3 pawns.", impact=25.0, against=True)

    plan = answer_plan([MOVE, blunder, EVAL, LINE, FORK, loses, DEVELOPS], AFTER)

    assert [f.id for f in plan.facts] == ["F1", "F2", "F6"]


def test_a_bad_move_with_nothing_against_it_is_unclear() -> None:
    blunder = Fact("F2", "quality", "Nd4 is a blunder.", impact=40.0, against=True)

    plan = answer_plan([MOVE, blunder, EVAL, LINE, FORK], AFTER)

    assert plan.unclear
    assert [f.id for f in plan.facts] == ["F1", "F2", "F3", "F4"]


def _reply(*sentences: tuple[str, list[str]]) -> str:
    return json.dumps({"sentences": [{"text": t, "facts": ids} for t, ids in sentences]})


def test_supported_sentences_pass_and_recall_is_full() -> None:
    plan = answer_plan(ALL, AFTER)
    out = plan_check(
        _reply(
            ("White plays Nd4, a good move.", ["F1", "F2"]),
            ("The knight on d4 forks the rook on b5 and the queen on f5.", ["F5"]),
        ),
        plan,
    )
    assert [s.fact_ids for s in out.sentences] == [["F1", "F2"], ["F5"], ["F6"]]
    assert out.sentences[2].text == MATERIAL.text
    assert out.templated == 1
    assert out.items == 4


def test_a_wrong_sentence_becomes_its_template() -> None:
    plan = answer_plan(ALL, AFTER)
    out = plan_check(
        _reply(
            ("White plays Nd4, a blunder.", ["F1", "F2"]),
            ("The knight forks the rook on b5 and the queen on f5.", ["F5"]),
            ("White loses 5 pawns of material.", ["F6"]),
        ),
        plan,
    )
    texts = [s.text for s in out.sentences]
    assert texts[:2] == [MOVE.text, QUALITY.text]
    assert texts[3] == MATERIAL.text
    assert out.templated == 3


def test_unknown_ids_and_bad_json_fall_back() -> None:
    plan = answer_plan(ALL, AFTER)
    out = plan_check(_reply(("White plays Nd4.", ["F9"])), plan)
    assert out.templated == 4
    assert plan_check("not json", plan).templated == 4
    fenced = "```json\n" + _reply(("White plays Nd4.", ["F1"])) + "\n```"
    assert plan_check(fenced, plan).templated == 3


def test_prompt_lists_only_the_plan() -> None:
    plan = answer_plan(ALL, AFTER)
    text = PLAN_PROMPT.format(side="White", san="Nd4", facts="\n".join(f.id for f in plan.facts))
    assert '{"sentences"' in text
    assert "F7" not in text


# G2f3: sentence check v3.

MATE = Fact("F6", "mate", "After Nd4, White mates in 2.", because=True)


def _kept(text: str, ids: list[str], plan_facts: list[Fact]) -> bool:
    """True when check v3 keeps the sentence as written."""
    out = plan_check(_reply((text, ids)), Plan(plan_facts, unclear=False))
    return any(s.text == text for s in out.sentences) and out.templated < len(plan_facts)


def test_v3_drops_an_idea_or_outcome_the_fact_does_not_name() -> None:
    facts = [MOVE, FORK]
    assert _kept("The knight on d4 forks the rook on b5 and the queen on f5.", ["F5"], facts)
    assert not _kept("The knight on d4 pins the rook on b5.", ["F5"], facts)
    assert not _kept("Nd4 sets up a mating attack.", ["F1"], facts)
    assert not _kept("White plays Nd4 and wins material.", ["F1"], facts)
    assert not _kept("White plays Nd4 to develop.", ["F1"], facts)


def test_v3_allows_check_and_mate_from_move_symbols() -> None:
    check = Fact("F1", "move", "White plays Qg4+.")
    mate = Fact("F1", "move", "Black plays Qxb2#.")
    assert _kept("White plays Qg4+, giving check.", ["F1"], [check])
    assert _kept("Black plays Qxb2#, checkmate.", ["F1"], [mate])
    assert not _kept("White plays Qg4+, and it is mate.", ["F1"], [check])


def test_v3_drops_a_piece_the_fact_does_not_name() -> None:
    facts = [MOVE, FORK]
    assert _kept("White moves the knight to d4.", ["F1"], facts)
    assert not _kept("White plays Nd4 to hit the bishop.", ["F1"], facts)
    assert not _kept("The knight on d4 forks the king.", ["F5"], facts)


def test_v3_needs_two_facts_for_a_cause() -> None:
    facts = [MOVE, MATE]
    assert _kept("White plays Nd4 because White mates in 2.", ["F1", "F6"], facts)
    assert not _kept("White mates in 2 after Nd4 because it leads to mate.", ["F6"], facts)
    assert not _kept("Nd4 leads to mate in 2.", ["F6"], facts)


def test_prompt_names_the_v3_rules() -> None:
    assert "idea" in PLAN_PROMPT
    assert "piece" in PLAN_PROMPT
    assert "another fact" in PLAN_PROMPT
