"""Tests for the claim check: sentence splitting, citations and the template fallback."""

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
