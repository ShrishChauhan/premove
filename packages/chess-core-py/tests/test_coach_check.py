"""Tests for the claim check: sentence splitting, citations and the template fallback."""

import pytest

from premove_chess.coach_check import claim_check, split_sentences
from premove_chess.coach_facts import Fact

FACTS = [
    Fact("F1", "move", "White plays Nd6+."),
    Fact("F2", "check", "Nd6+ gives check."),
    Fact("F3", "theme", "The line after Nd6+ contains the theme fork. The rook is on c8."),
]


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


# The stricter product check: numbers, quality words and reasons.

GRADED = [
    Fact("F1", "move", "White plays Bg5."),
    Fact("F2", "quality", "Bg5 is a blunder. It costs White 25 points of win chance."),
    Fact("F3", "eval", "After Bg5, White's win chance is 50%."),
    Fact("F4", "hanging", "After Bg5, White's bishop on g5 is hanging."),
    Fact("F5", "material", "In that line, White loses 3 pawns of material."),
]


@pytest.mark.parametrize(
    "sentence",
    [
        "After Bg5, White's win chance is 70% [F3].",
        "Bg5 costs White 40 points of win chance [F2].",
        "White loses 5 pawns [F5].",
        "Bg5 is a mistake [F2].",
        "Bg5 is the best move [F1].",
        "Bg5 is a blunder because the bishop is weak [F2].",
        "White plays Bg5 so that Black loses the game [F1, F3].",
    ],
)
def test_claim_check_drops_unheld_numbers_qualities_and_reasons(sentence: str) -> None:
    assert claim_check(sentence, GRADED).kept == []


@pytest.mark.parametrize(
    "sentence",
    [
        "After Bg5, White's win chance is 50% [F3].",
        "Bg5 is a blunder that costs 25 points [F2].",
        "Bg5 is a blunder because the bishop on g5 is hanging [F2, F4].",
        "White loses 3 pawns [F5].",
        "After Bg5, White's win chance is 50 percent [F3].",
        "After Bg5, White's win chance is 50.0% [F3].",
        # A plain relative clause gives no reason (validation, Dec 1).
        "White plays Bg5, which is a blunder that costs 25 points [F1, F2].",
    ],
)
def test_claim_check_keeps_held_numbers_qualities_and_reasons(sentence: str) -> None:
    assert claim_check(sentence, GRADED).kept == [0]


def test_claim_check_falls_back_when_every_strict_rule_fails() -> None:
    text = "Bg5 is a mistake [F2]. White wins 9 pawns [F5]. It loses, so that Black wins [F1]."
    result = claim_check(text, GRADED)
    assert result.kept == []
    assert result.fallback
