"""Card sessions (design row D10): which 4 positions train one card. Pure."""

from datetime import datetime
from uuid import UUID

from session_builders import GAME_A, GAME_B, T0, at, puzzle_pool, row

from premove.sessions.card import CARD_ITEMS, CARD_THEMES, card_items
from premove.sessions.types import MoveRow, PuzzleRow
from premove_chess import ErrorClass

HANGING = "hanging-piece"
KINGS = ("4k3", "5k2", "6k1", "7k", "k7", "1k6")
"""Black king squares. Each one gives another position."""


def loose_knight(index: int) -> str:
    """White to move. The queen on d2 takes the loose knight on d5."""
    return f"{KINGS[index]}/8/8/3n4/8/8/3Q4/4K3 w - -"


def own(
    index: int, game: UUID = GAME_A, played_at: datetime = T0, error: ErrorClass = "mistake"
) -> MoveRow:
    """An own-game mistake where the best move takes the loose knight."""
    return row(
        epd=loose_knight(index),
        move="e1f1",
        best="d2d5",
        error=error,
        game=game,
        ply=5 + 2 * index,
        played_at=played_at,
    )


def loose_puzzle(index: int, rating: int) -> PuzzleRow:
    """Black plays h7h6, then White takes the loose knight."""
    return PuzzleRow(
        puzzle_id=f"h{index}",
        fen=f"{KINGS[index]}/7p/8/3n4/8/8/3Q4/4K3 b - - 0 1",
        moves=("h7h6", "d2d5"),
        rating=rating,
        themes=("hangingPiece",),
    )


def test_four_own_game_positions_fill_the_session() -> None:
    moves = [own(i) for i in range(5)]

    items = card_items(HANGING, moves, (), 1500)

    assert len(items) == CARD_ITEMS == 4
    assert {item.source for item in items} == {"user_game"}
    assert {item.role for item in items} == {"core"}
    assert all(item.solution_uci == ("d2d5",) for item in items)


def test_own_games_come_first_then_puzzles() -> None:
    moves = [own(0), own(1)]
    puzzles = [loose_puzzle(2, 1500), loose_puzzle(3, 1500), loose_puzzle(4, 1500)]

    items = card_items(HANGING, moves, puzzles, 1500)

    assert [item.source for item in items] == ["user_game"] * 2 + ["lichess_puzzle"] * 2


def test_the_newest_game_comes_first() -> None:
    older = own(0, game=GAME_B, played_at=at(0))
    newer = own(1, game=GAME_A, played_at=at(60))
    puzzles = [loose_puzzle(i, 1500) for i in (2, 3, 4)]

    items = card_items(HANGING, [older, newer], puzzles, 1500)

    assert [item.epd for item in items[:2]] == [loose_knight(1), loose_knight(0)]


def test_puzzles_nearest_the_target_come_first() -> None:
    puzzles = [loose_puzzle(0, 2100), loose_puzzle(1, 1510), loose_puzzle(2, 1400)]
    puzzles += [loose_puzzle(3, 1600), loose_puzzle(4, 900)]

    items = card_items(HANGING, (), puzzles, 1500)

    assert [item.rating for item in items] == [1510, 1400, 1600, 2100]


def test_a_lichess_theme_without_a_detector_hit_stays_out() -> None:
    labelled = [
        PuzzleRow(p.puzzle_id, p.fen, p.moves, p.rating, ("hangingPiece",))
        for p in puzzle_pool([1500, 1500])
    ]
    puzzles = [*labelled, *(loose_puzzle(i, 1700) for i in range(4))]

    items = card_items(HANGING, (), puzzles, 1500)

    assert {item.puzzle_id for item in items} == {"h0", "h1", "h2", "h3"}


def test_a_move_of_another_idea_stays_out() -> None:
    quiet = row(tags=("center:open",))
    moves = [quiet, *(own(i) for i in range(3))]

    assert card_items(HANGING, moves, (), 1500) == []


def test_which_blunder_and_good_moves_never_count() -> None:
    good = row(epd=loose_knight(0), move="d2d5", best="d2d5", error="good")
    blunder_choice = row(epd=loose_knight(1), move="d2d5", best="e1f1", error="blunder")
    moves = [good, blunder_choice, own(2), own(3), own(4)]

    assert card_items(HANGING, moves, (), 1500) == []


def test_no_position_appears_twice() -> None:
    same = [own(0, game=GAME_A), own(0, game=GAME_B), own(1), own(2)]

    assert card_items(HANGING, same, (), 1500) == []


def test_fewer_than_four_gives_an_empty_session() -> None:
    assert card_items(HANGING, [own(i) for i in range(3)], (), 1500) == []


def test_a_practical_card_fills_from_own_game_tags_only() -> None:
    moves = [
        row(epd=loose_knight(i), best="d2d5", tags=("center:open",), ply=3 + i) for i in range(4)
    ]

    items = card_items("open-center", moves, (), 1500)

    assert len(items) == 4
    assert "open-center" not in CARD_THEMES
    assert CARD_THEMES[HANGING] == "hangingPiece"
