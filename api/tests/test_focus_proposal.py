"""The focus proposal, its templates and the check-in turns. Pure, no database."""

from datetime import date

import pytest
from session_builders import CAPTURE, GAME_A, GAME_B, row

from premove.focus import (
    MIN_MISSES,
    KindEvidence,
    check_in,
    confirm_text,
    evidence,
    evidence_text,
    offer_text,
    rank,
)
from premove.focus.proposal import _key, source_for
from premove.focus.templates import ASK, LABELS, NO_GAMES, no_pattern_text
from premove.sessions.types import MoveRow, PlannedItem
from premove_chess import Cp, mover_drop

# Win chance for White: Cp(300) is 75, Cp(100) is 59, Cp(0) is 50.


def counts(rows: list[KindEvidence]) -> dict[str, int]:
    return {e.kind: e.misses for e in rows}


# evidence


def test_no_moves_give_zero_in_every_kind() -> None:
    assert counts(evidence([])) == {
        "conversion": 0,
        "better_move": 0,
        "which_blunder": 0,
        "anything_here": 0,
    }


def test_each_kind_follows_the_item_rules() -> None:
    forcing = row(ply=1)
    quiet = row(best="b1c3", ply=2)
    blunder = row(error="blunder", ply=3)
    good = row(error="good", ply=4)

    assert counts(evidence([forcing, quiet, blunder, good])) == {
        "conversion": 0,
        "better_move": 2,
        "which_blunder": 1,
        "anything_here": 1,
    }


def test_a_conversion_miss_counts_once() -> None:
    miss = row(before=Cp(300), after=Cp(100))

    assert counts(evidence([miss])) == {
        "conversion": 1,
        "better_move": 0,
        "which_blunder": 0,
        "anything_here": 0,
    }


def test_lost_sums_the_movers_drop() -> None:
    first = row(ply=1)
    second = row(ply=2, game=GAME_B, before=Cp(100), after=Cp(-100))
    expected = sum(mover_drop(r.epd, r.eval_before, r.eval_after) for r in (first, second))

    (better,) = [e for e in evidence([first, second]) if e.kind == "better_move"]

    assert better.lost == expected


# rank


def test_rank_orders_by_lost() -> None:
    ranked = rank(
        [
            KindEvidence("conversion", 2, 10.0),
            KindEvidence("better_move", 3, 30.0),
            KindEvidence("which_blunder", 2, 20.0),
            KindEvidence("anything_here", 9, 5.0),
        ]
    )

    assert [e.kind for e in ranked] == [
        "better_move",
        "which_blunder",
        "conversion",
        "anything_here",
    ]


def test_rank_ties_follow_the_round_order() -> None:
    ranked = rank(
        [
            KindEvidence("anything_here", 2, 10.0),
            KindEvidence("which_blunder", 2, 10.0),
            KindEvidence("better_move", 2, 10.0),
            KindEvidence("conversion", 2, 10.0),
        ]
    )

    assert [e.kind for e in ranked] == [
        "conversion",
        "better_move",
        "which_blunder",
        "anything_here",
    ]


def test_rank_drops_kinds_with_too_few_misses() -> None:
    ranked = rank(
        [
            KindEvidence("conversion", MIN_MISSES - 1, 90.0),
            KindEvidence("better_move", MIN_MISSES, 10.0),
        ]
    )

    assert [e.kind for e in ranked] == ["better_move"]


# templates


def test_evidence_text_uses_plural_forms() -> None:
    assert evidence_text("which_blunder", 3, 20) == (
        "In your last 20 games, 3 of your moves were blunders."
    )
    assert evidence_text("conversion", 2, 20) == (
        "In your last 20 games, 2 winning or drawn positions slipped away."
    )
    assert evidence_text("better_move", 4, 20) == (
        "In your last 20 games, a check, capture or promotion was better than your move 4 times."
    )
    assert evidence_text("anything_here", 5, 20) == (
        "In your last 20 games, a quiet move was best and you missed it 5 times."
    )


def test_evidence_text_uses_singular_forms() -> None:
    assert evidence_text("which_blunder", 1, 1) == (
        "In your last game, 1 of your moves was a blunder."
    )
    assert evidence_text("conversion", 1, 1) == (
        "In your last game, 1 winning or drawn position slipped away."
    )
    assert evidence_text("better_move", 1, 1) == (
        "In your last game, a check, capture or promotion was better than your move once."
    )
    assert evidence_text("anything_here", 1, 1) == (
        "In your last game, a quiet move was best and you missed it once."
    )


def test_offer_text_names_seven_days() -> None:
    assert offer_text("conversion") == "Train conversion for 7 days?"


def test_confirm_text_formats_the_end_date() -> None:
    assert confirm_text("conversion", date(2026, 12, 8)) == (
        "Focus set: Convert winning positions, until Tue Dec 8."
    )


# check_in


def blunders(count: int) -> list[MoveRow]:
    return [row(error="blunder", ply=2 * i + 1) for i in range(count)]


def test_a_proposal_starts_in_propose() -> None:
    turn = check_in(blunders(3), 20)

    assert turn.state == "propose"
    top = turn.proposals[0]
    assert top.kind == "better_move"
    assert turn.propose_text == (evidence_text("better_move", 3, 20), offer_text("better_move"))
    assert turn.ask_text == (ASK,)


def test_proposals_carry_label_count_and_evidence() -> None:
    turn = check_in(blunders(2), 20)

    assert [(p.kind, p.label, p.misses, p.evidence) for p in turn.proposals] == [
        ("better_move", LABELS["better_move"], 2, evidence_text("better_move", 2, 20)),
        ("which_blunder", LABELS["which_blunder"], 2, evidence_text("which_blunder", 2, 20)),
    ]


def test_choices_list_the_four_kinds_in_round_order() -> None:
    turn = check_in([], 0)

    assert [(c.kind, c.label) for c in turn.choices] == [
        ("conversion", "Convert winning positions"),
        ("better_move", "Find forcing moves"),
        ("which_blunder", "Spot blunders before you play"),
        ("anything_here", "Find quiet moves"),
    ]


def test_no_games_start_in_ask() -> None:
    turn = check_in([], 0)

    assert (turn.state, turn.proposals, turn.propose_text) == ("ask", (), ())
    assert turn.ask_text == (NO_GAMES, ASK)


def test_no_pattern_starts_in_ask() -> None:
    turn = check_in([row(ply=1, game=GAME_A)], 20)

    assert (turn.state, turn.proposals) == ("ask", ())
    assert turn.ask_text == (no_pattern_text(20), ASK)
    assert no_pattern_text(20) == "No clear pattern in your last 20 games."
    assert no_pattern_text(1) == "No clear pattern in your last game."


# source_for


def test_the_top_ranked_kind_is_proposed() -> None:
    assert source_for("better_move", evidence(blunders(3))) == ("proposed", 3)


def test_another_ranked_kind_is_an_alternative() -> None:
    assert source_for("which_blunder", evidence(blunders(3))) == ("alternative", 3)


def test_an_unranked_kind_is_chosen_with_its_count() -> None:
    entries = evidence(blunders(1))

    assert counts(entries)["better_move"] == 1
    assert source_for("better_move", entries) == ("chosen", 1)


def test_no_moves_give_chosen_with_zero() -> None:
    assert source_for("conversion", evidence([])) == ("chosen", 0)


def test_an_own_game_item_without_origin_raises() -> None:
    item = PlannedItem(
        role="core", kind="better_move", source="user_game", epd=CAPTURE, solution_uci=("f3e5",)
    )

    with pytest.raises(ValueError, match="needs game_id and ply"):
        _key(item)
