"""`concepts_for`: which concept cards an item shows. Our detector decides, never a label."""

import chess
import pytest

from premove.concepts.match import CARD_KEYS, concepts_for

START = chess.STARTING_BOARD_FEN + " w KQkq -"
# White to move. Nc7+ forks the king on e8 and the rook on a8. White takes the rook.
FORK = "r3k3/8/8/3N4/8/8/8/4K3 w - -"
FORK_LINE = ["d5c7", "e8d7", "c7a8"]


def test_a_fork_line_gives_the_fork_card() -> None:
    assert concepts_for(FORK, FORK_LINE, [], "better_move") == ["fork"]


def test_a_quiet_line_gives_nothing() -> None:
    assert concepts_for(START, ["e2e4"], [], "anything_here") == []


@pytest.mark.parametrize(
    ("tag", "key"),
    [
        ("center:open", "open-center"),
        ("center:closed", "closed-center"),
        ("time:rushed-critical", "slow-down-critical"),
        ("time:slow-flexible", "save-time-easy"),
    ],
)
def test_a_tag_gives_its_card(tag: str, key: str) -> None:
    assert concepts_for(START, ["e2e4"], ["phase:opening", tag], "anything_here") == [key]


def test_a_mixed_center_gives_no_card() -> None:
    assert concepts_for(START, ["e2e4"], ["center:mixed"], "anything_here") == []


def test_a_conversion_item_gives_the_conversion_card() -> None:
    assert concepts_for(START, ["e2e4"], [], "conversion") == ["convert-winning-position"]


def test_cards_come_in_library_order() -> None:
    tags = ["time:rushed-critical", "center:open"]

    found = concepts_for(FORK, FORK_LINE, tags, "conversion")

    assert found == ["fork", "open-center", "slow-down-critical", "convert-winning-position"]


def test_an_illegal_line_gives_tag_cards_only() -> None:
    assert concepts_for(START, ["e2e5"], ["center:closed"], "better_move") == ["closed-center"]


def test_a_lichess_label_without_a_detector_hit_gives_no_card() -> None:
    assert concepts_for(START, ["e2e4"], ["fork", "mateIn1"], "puzzle") == []


def test_every_key_is_lowercase_kebab_case() -> None:
    assert len(CARD_KEYS) == 15
    assert all(key.replace("-", "").isalnum() and key == key.lower() for key in CARD_KEYS)
