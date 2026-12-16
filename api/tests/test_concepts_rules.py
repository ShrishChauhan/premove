"""Your rule in your words (design row D17): the arm, the rule card, ask, quote and text. Pure."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from premove.concepts.rules import (
    RULE_MAX,
    RuleRow,
    ask_card,
    clean_rule,
    open_keys,
    quote_of,
    retest_card,
    rule_arm,
    rule_card,
    rule_props,
    with_rules,
)
from premove.sessions.ghost import ghost_arm
from premove.sessions.schemas import RuleQuote, TodayItem, TodaySession

USER = UUID("0193f0a0-0000-7000-8000-000000000001")
SAVED = datetime(2026, 12, 2, 18, 30, tzinfo=UTC)
NEW = RuleRow(text=None, saved_at=None, offered_at=None)
OFFERED = RuleRow(text=None, saved_at=None, offered_at=SAVED)
WRITTEN = RuleRow(text="Count the defenders first.", saved_at=SAVED, offered_at=SAVED)


def key_in(arm: str) -> str:
    """A card key whose arm for `USER` is `arm`."""
    return next(k for k in (f"card-{n}" for n in range(100)) if rule_arm(USER, k) == arm)


PROMPT = key_in("prompt")
NONE = key_in("none")


# rule_arm


def test_the_arm_is_stable_for_one_user_and_card() -> None:
    assert {rule_arm(USER, "fork") for _ in range(5)} == {rule_arm(USER, "fork")}


def test_both_arms_occur_near_half_each_over_200_cards() -> None:
    arms = [rule_arm(USER, f"card-{n}") for n in range(200)]

    assert set(arms) == {"prompt", "none"}
    assert 70 <= arms.count("prompt") <= 130


def test_the_arm_varies_by_user() -> None:
    arms = {rule_arm(uuid4(), "fork") for _ in range(40)}

    assert arms == {"prompt", "none"}


def test_the_arm_salt_differs_from_d11() -> None:
    # The same text under the D11 salt would pair the two arms on every pair.
    item = UUID("0193f0a0-0000-7000-8000-0000000000aa")
    pairs = {(rule_arm(u, str(item)), ghost_arm(u, item)) for u in (uuid4() for _ in range(100))}

    assert len(pairs) == 4


def test_the_arm_is_fixed_across_processes() -> None:
    # SHA-256 of "d17/<user>/<card>". An even first byte means prompt.
    assert rule_arm(USER, "fork") == "prompt"
    assert rule_arm(USER, "pin") == "none"


# rule_card, ask_card, open_keys


def test_the_rule_card_is_the_first_met_and_practised_key() -> None:
    rows = {"a": NEW, "b": NEW, "c": NEW}

    assert rule_card(["a", "b", "c"], rows, {"b", "c"}) == "b"


def test_no_practised_key_gives_no_rule_card() -> None:
    assert rule_card(["a", "b"], {"a": NEW, "b": NEW}, set()) is None


def test_a_practised_key_the_user_has_not_met_is_no_rule_card() -> None:
    assert rule_card(["a"], {}, {"a"}) is None


def test_ask_names_a_practised_card_in_the_prompt_arm() -> None:
    assert ask_card([PROMPT], {PROMPT: NEW}, {PROMPT}, USER) == PROMPT


def test_ask_is_empty_in_the_none_arm() -> None:
    assert ask_card([NONE], {NONE: NEW}, {NONE}, USER) is None


def test_ask_is_empty_once_the_card_was_offered() -> None:
    assert ask_card([PROMPT], {PROMPT: OFFERED}, {PROMPT}, USER) is None


def test_ask_is_empty_for_a_card_not_practised() -> None:
    assert ask_card([PROMPT], {PROMPT: NEW}, set(), USER) is None


def test_an_offered_first_card_hides_a_later_card() -> None:
    # The save side offers the rule card only, so ask must not fall through to the next key.
    rows = {NONE: OFFERED, PROMPT: NEW}

    assert ask_card([NONE, PROMPT], rows, {NONE, PROMPT}, USER) is None


def test_open_keys_are_met_and_never_offered() -> None:
    assert open_keys({"a": NEW, "b": OFFERED, "c": WRITTEN}) == {"a"}


# quote_of, retest_card


def test_the_quote_is_the_first_card_with_a_rule() -> None:
    rows = {"a": OFFERED, "b": WRITTEN}

    assert quote_of(["a", "b"], rows) == RuleQuote(
        concept_key="b", text="Count the defenders first.", saved_at=SAVED
    )


def test_no_rule_gives_no_quote() -> None:
    assert quote_of(["a"], {"a": OFFERED}) is None


def test_the_retest_card_is_the_first_offered_card() -> None:
    assert retest_card(["a", "b", "c"], {"a": NEW, "b": OFFERED, "c": WRITTEN}) == "b"
    assert retest_card(["a"], {"a": NEW}) is None


# with_rules


def item(*concepts: str) -> TodayItem:
    return TodayItem.model_validate(
        {
            "item_id": uuid4(),
            "role": "core",
            "kind": "puzzle",
            "source": "lichess_puzzle",
            "epd": "8/8/8/8/8/8/8/K6k w - -",
            "solution_uci": ["a1a2"],
            "themes": [],
            "rating": 1500,
            "concepts": list(concepts),
        }
    )


def test_with_rules_fills_ask_and_quote_per_item() -> None:
    session = TodaySession(
        day=SAVED.date(),
        session_id=uuid4(),
        status="started",
        items=[item(PROMPT), item("w"), item("x")],
    )
    rows = {PROMPT: NEW, "w": WRITTEN}

    out = with_rules(session, USER, rows, {PROMPT, "w"})

    assert [i.rule_ask for i in out.items] == [PROMPT, None, None]
    assert out.items[0].rule_quote is None
    quote = out.items[1].rule_quote
    assert quote is not None and quote.text == WRITTEN.text
    assert out.items[2].rule_quote is None


# clean_rule


def test_clean_rule_joins_lines_and_spaces() -> None:
    assert clean_rule("  Count\n the\tdefenders   first. ") == "Count the defenders first."


def test_clean_rule_drops_control_and_format_characters() -> None:
    assert clean_rule("Pin\x00 the\u200b knight\x1b") == "Pin the knight"


def test_clean_rule_keeps_markup_as_plain_text() -> None:
    assert clean_rule("<b>Check</b> & capture") == "<b>Check</b> & capture"


def test_clean_rule_takes_the_cap_and_refuses_one_more() -> None:
    assert clean_rule("x" * RULE_MAX) == "x" * RULE_MAX
    with pytest.raises(ValueError, match="140"):
        clean_rule("x" * (RULE_MAX + 1))


@pytest.mark.parametrize("text", ["", "   ", "\n\t", "\x00"])
def test_clean_rule_refuses_empty_text(text: str) -> None:
    with pytest.raises(ValueError, match="empty"):
        clean_rule(text)


# rule_props


def test_the_props_hold_no_text() -> None:
    session_id, item_id = uuid4(), uuid4()

    assert rule_props("prompt", session_id, item_id, "fork") == {
        "session_id": str(session_id),
        "item_id": str(item_id),
        "concept_key": "fork",
        "arm": "prompt",
    }
