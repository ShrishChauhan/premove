"""The seeded concept cards are verified: each example shows its idea to our detector."""

import re
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.concepts.match import CARD_KEYS, THEME_CARDS
from premove_chess.themes import puzzle_start, tag_puzzle

pytestmark = pytest.mark.anyio

CATEGORIES = {"tactics", "middlegame", "endgame", "practical"}
MATE_CARDS = {"mate-in-1", "mate-in-2", "back-rank-mate"}
# A square name such as e4. Summaries state a general idea, never a position.
SQUARE = re.compile(r"\b[a-h][1-8]\b")
SENTENCE_END = re.compile(r"[.!?](\s|$)")


async def cards(db: AsyncConnection) -> list[Any]:
    result = await db.execute(
        text(
            "SELECT key, category, title, summary, example_fen, example_uci, source"
            " FROM concepts ORDER BY key"
        )
    )
    return list(result)


async def test_the_library_holds_every_matched_card(db: AsyncConnection) -> None:
    assert {card.key for card in await cards(db)} == set(CARD_KEYS)


async def test_every_category_is_known(db: AsyncConnection) -> None:
    assert {card.category for card in await cards(db)} <= CATEGORIES


async def test_every_summary_is_short_and_names_no_square(db: AsyncConnection) -> None:
    for card in await cards(db):
        assert card.title, card.key
        assert 1 <= len(SENTENCE_END.findall(card.summary)) <= 2, card.key
        assert not SQUARE.search(card.summary), card.key


async def test_tactics_examples_show_their_theme_to_our_detector(db: AsyncConnection) -> None:
    theme_of = {key: theme for theme, key in THEME_CARDS.items()}
    tactics = [card for card in await cards(db) if card.category == "tactics"]

    assert {card.key for card in tactics} == set(theme_of)
    for card in tactics:
        assert card.source.startswith("lichess-puzzle:"), card.key
        assert theme_of[card.key] in tag_puzzle(card.example_fen, card.example_uci), card.key


async def test_mate_examples_end_in_checkmate(db: AsyncConnection) -> None:
    for card in await cards(db):
        if card.key not in MATE_CARDS:
            continue
        board, line = puzzle_start(card.example_fen, card.example_uci)
        for move in line:
            board.push_uci(move)
        assert board.is_checkmate(), card.key


async def test_cards_without_a_detector_carry_no_example(db: AsyncConnection) -> None:
    for card in await cards(db):
        if card.category != "tactics":
            assert (card.example_fen, card.example_uci) == (None, None), card.key
