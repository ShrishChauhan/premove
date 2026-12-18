"""Slide items (c8 PR 4): the worst own move of a slow slide, and the G14 arm. Pure."""

from datetime import date
from uuid import UUID, uuid4

from session_builders import CAPTURE, GAME_A, GAME_B, WHITE_POSITIONS, at, row

from premove.games.seams import seam_arm
from premove.sessions.loss_review import review_arm
from premove.sessions.schemas import TodayItem, TodaySession
from premove.sessions.slide_items import slide_arm, slide_items, with_ideas, without_ideas
from premove.sessions.types import MoveRow
from premove_chess import Cp

START, PLAYED, BEST = WHITE_POSITIONS[0]

# White's evals before and after each own move, from ply 1. No move drops 10 points.
# The run loses about 18 points from 50. Ply 5 drops the most, about 8 points.
SLIDE_EVALS = ((0, -30), (-30, -60), (-60, -150), (-150, -180), (-180, -200), (-200, -220))
TAIL_EVALS = ((-220, -230), (-230, -240))


def slide_game(
    game: UUID = GAME_A,
    minutes: int = 60,
    evals: tuple[tuple[int, int], ...] = SLIDE_EVALS + TAIL_EVALS,
    first_ply: int = 1,
) -> list[MoveRow]:
    return [
        row(
            epd=START,
            move=PLAYED,
            best=BEST,
            before=Cp(before),
            after=Cp(after),
            error="good",
            game=game,
            ply=first_ply + 2 * index,
            played_at=at(minutes),
        )
        for index, (before, after) in enumerate(evals)
    ]


def test_the_worst_slide_move_becomes_the_item() -> None:
    items = slide_items(slide_game())

    assert len(items) == 1
    item = items[0]
    assert (item.game_id, item.ply, item.epd) == (GAME_A, 5, START)
    assert (item.solution_uci, item.source, item.role) == ((BEST,), "user_game", "core")


def test_a_quiet_best_move_asks_anything_here_and_a_forcing_one_better_move() -> None:
    quiet = slide_items(slide_game())[0]
    rows = slide_game()
    rows[2] = row(epd=CAPTURE, before=Cp(-60), after=Cp(-150), error="good", ply=5)
    forcing = slide_items(rows)[0]

    assert quiet.kind == "anything_here"
    assert (forcing.kind, forcing.solution_uci) == ("better_move", ("f3e5",))


def test_a_game_without_a_slide_gives_no_item() -> None:
    flat = tuple((0, 0) for _ in range(8))
    assert slide_items(slide_game(evals=flat)) == []
    assert slide_items([]) == []


def test_a_missing_ply_ends_the_run() -> None:
    rows = slide_game()
    del rows[3]
    assert slide_items(rows) == []


def test_the_played_best_move_gives_no_item() -> None:
    rows = slide_game()
    rows[2] = row(epd=START, move=BEST, best=BEST, before=Cp(-60), after=Cp(-150), ply=5)
    assert slide_items(rows) == []


def test_the_newest_game_comes_first() -> None:
    old = slide_game(GAME_A, minutes=10)
    new = slide_game(GAME_B, minutes=90)

    items = slide_items([*old, *new])

    assert [item.game_id for item in items] == [GAME_B, GAME_A]


def test_moves_arrive_in_any_order() -> None:
    assert slide_items(reversed(slide_game())) == slide_items(slide_game())


def test_black_slides_count_from_black_s_view() -> None:
    black = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq -"
    rows = [
        row(
            epd=black,
            move="a7a6",
            best="e7e5",
            before=Cp(-before),
            after=Cp(-after),
            error="good",
            ply=2 + 2 * index,
        )
        for index, (before, after) in enumerate(SLIDE_EVALS + TAIL_EVALS)
    ]

    items = slide_items(rows)

    assert [(item.ply, item.solution_uci) for item in items] == [(6, ("e7e5",))]


def test_the_arm_is_stable_and_splits_near_half() -> None:
    user = uuid4()
    arms = [slide_arm(uuid4()) for _ in range(200)]

    assert slide_arm(user) == slide_arm(user)
    assert 70 <= arms.count("slide") <= 130


def test_the_arm_is_salted_apart_from_g13_and_d22() -> None:
    users = [uuid4() for _ in range(60)]
    g13 = [(slide_arm(u) == "slide") == (review_arm(u) == "review") for u in users]
    d22 = [(slide_arm(u) == "slide") == (seam_arm(u) == "seams") for u in users]
    assert any(g13) and not all(g13)
    assert any(d22) and not all(d22)


# c12c: the idea of the slide


IDLE_EVALS = ((0, -50), (-50, -100), (-100, -150), (-150, -160), (-160, -170), (-170, -180))


def idle_game(line: tuple[str, ...]) -> list[MoveRow]:
    """White makes pawn moves on the same board while Black has two knights out."""
    idle = "r1bqkb1r/pppppppp/2n2n2/8/8/8/PPPPPPPP/RNBQKBNR w KQkq -"
    return [
        row(
            epd=idle,
            move="a2a3",
            best=line[0],
            before=Cp(before),
            after=Cp(after),
            error="good",
            ply=1 + 2 * index,
            line=line,
        )
        for index, (before, after) in enumerate(IDLE_EVALS)
    ]


def test_a_slide_item_names_its_idea() -> None:
    assert [i.slide_idea for i in slide_items(idle_game(("g1f3", "d7d5")))] == ["development"]
    assert [i.slide_idea for i in slide_items(idle_game(("e2e4", "d7d5")))] == [None]


def test_a_line_that_does_not_replay_names_nothing() -> None:
    items = slide_items(idle_game(("e2e4", "e2e4")))

    assert [item.slide_idea for item in items] == [None]


def test_ideas_go_on_slide_items_and_the_flag_clears_them() -> None:
    def item(role: str) -> TodayItem:
        return TodayItem.model_validate(
            {
                "item_id": uuid4(),
                "role": role,
                "kind": "better_move",
                "source": "user_game",
                "epd": START,
                "solution_uci": [BEST],
                "themes": [],
                "rating": None,
            }
        )

    slide, other, close = item("core"), item("core"), item("close")
    session = TodaySession(
        day=date(2026, 12, 18), session_id=uuid4(), status="scheduled", items=[slide, other, close]
    )

    marked = with_ideas(session, {slide.item_id: "pair", close.item_id: "pair"})

    assert [i.slide_idea for i in marked.items] == ["pair", None, None]
    assert without_ideas(marked) == session
