import json
from dataclasses import asdict, replace
from itertools import pairwise
from pathlib import Path
from typing import Any
from uuid import UUID

import chess
import pytest
from session_builders import (
    BLACK_CAPTURE,
    CAPTURE,
    CHECK,
    GAME_A,
    GAME_B,
    PROMOTION,
    at,
    conversion_rows,
    puzzle_pool,
    row,
)

from premove.sessions.candidates import puzzle_item
from premove.sessions.compose import compose, predicted_success, targets
from premove.sessions.difficulty import target_rating
from premove.sessions.slide_mix import SlideShare, positional_slots
from premove.sessions.success_target import SUCCESS_TARGETS
from premove.sessions.types import (
    DueRetest,
    Focus,
    MoveRow,
    PlannedItem,
    PlannerInput,
    PuzzleRow,
    SolvedItem,
)
from premove_chess import Cp, Eval, Mate

FIXTURES = Path(__file__).parent / "fixtures" / "sessions"
SEED = 20261124

# Rating 1500, middle arm 80 %. Targets: core 1259, stretch 1500, warm-up 1059, close 959.
POOL = puzzle_pool([900] * 3 + [1000] * 3 + [1200] * 8 + [1500] * 3)

# Game A is the newest. The warm-up is its conversion miss at ply 5 (forcing, highest drop).
WARM_UP = row(before=Cp(300), after=Cp(100), ply=5, played_at=at(60))
BETTER = row(epd=CHECK, move="g1f3", best="f1b5", ply=7, played_at=at(60))
BLUNDER = row(epd=PROMOTION, move="e1d2", best="a7a8q", error="blunder", game=GAME_B, ply=3)
QUIET = row(epd=BLACK_CAPTURE, move="e5d4", best="g8f6", error="inaccuracy", game=GAME_B, ply=8)

SOLVED = (
    SolvedItem(UUID(int=11), "user_game", "8/8/8/8/8/1k6/8/1K6 w - -", ("b1a1",), at(30)),
    SolvedItem(UUID(int=12), "lichess_puzzle", "8/8/8/8/8/2k5/8/2K5 w - -", ("c1d1",), at(10)),
)


def planner_input(**overrides: Any) -> PlannerInput:
    base = PlannerInput(
        moves=(WARM_UP, BETTER, BLUNDER, QUIET),
        game_ratings=(1500,) * 20,
        puzzles=POOL,
        solved=SOLVED,
    )
    return replace(base, **overrides)


def roles(items: list[PlannedItem]) -> list[str]:
    return [item.role for item in items]


def core(items: list[PlannedItem]) -> list[PlannedItem]:
    return [item for item in items if item.role in ("core", "stretch")]


def test_ten_minutes_gives_warm_up_five_core_and_close() -> None:
    items = compose(planner_input(), 10, SEED)
    assert roles(items) == ["warm_up", "core", "core", "stretch", "core", "core", "close"]
    stretch = items[3]
    assert stretch.kind == "puzzle" and stretch.rating == 1500


def test_five_minutes_gives_warm_up_two_core_and_close() -> None:
    items = compose(planner_input(), 5, SEED)
    assert roles(items) == ["warm_up", "core", "core", "close"]


def test_own_game_core_takes_one_item_per_source_per_round() -> None:
    items = compose(planner_input(), 10, SEED)
    own = sorted(item.kind for item in core(items) if item.source == "user_game")
    assert own == ["anything_here", "better_move", "which_blunder"]


def test_core_puzzles_aim_at_85_percent() -> None:
    items = compose(planner_input(), 10, SEED)
    puzzles = [item for item in items if item.role == "core" and item.kind == "puzzle"]
    assert [item.rating for item in puzzles] == [1200]


def test_no_two_adjacent_core_items_share_a_kind_when_avoidable() -> None:
    kinds = [item.kind for item in core(compose(planner_input(), 10, SEED))]
    assert all(first != second for first, second in pairwise(kinds))


def test_the_reorder_keeps_the_stretch_item_at_core_index_2() -> None:
    # Core before the reorder: better move, which blunder, two puzzles, then the stretch.
    # Alternating without the stretch would put a puzzle next to it.
    items = compose(planner_input(moves=(WARM_UP, BETTER, BLUNDER)), 10, SEED)
    assert [(item.role, item.kind) for item in core(items)] == [
        ("core", "puzzle"),
        ("core", "better_move"),
        ("stretch", "puzzle"),
        ("core", "which_blunder"),
        ("core", "puzzle"),
    ]


def test_warm_up_comes_from_the_newest_game() -> None:
    warm_up = compose(planner_input(), 10, SEED)[0]
    assert (warm_up.game_id, warm_up.ply, warm_up.kind) == (GAME_A, 5, "better_move")


def test_close_is_the_solved_item_with_the_oldest_solve() -> None:
    close = compose(planner_input(), 10, SEED)[-1]
    assert (close.kind, close.item_id, close.source) == ("review", UUID(int=12), "lichess_puzzle")


def test_close_skips_a_solved_item_already_in_the_session() -> None:
    same = SolvedItem(UUID(int=13), "user_game", CAPTURE, ("f3e5",), at(0))
    close = compose(planner_input(solved=(*SOLVED, same)), 10, SEED)[-1]
    assert close.item_id == UUID(int=12)


RETURNING = (
    SolvedItem(UUID(int=21), "lichess_puzzle", "8/8/8/8/8/3k4/8/3K4 w - -", ("d1e1",), at(80)),
    SolvedItem(UUID(int=22), "user_game", "8/8/8/8/8/4k3/8/4K3 w - -", ("e1f1",), at(70)),
)


def test_a_return_item_takes_one_core_slot() -> None:
    items = compose(planner_input(returning=RETURNING), 10, SEED)
    returned = [item for item in items if item.item_id in (UUID(int=21), UUID(int=22))]
    assert [(r.role, r.kind, r.item_id) for r in returned] == [("core", "review", UUID(int=21))]
    assert roles(items) == ["warm_up", "core", "core", "stretch", "core", "core", "close"]
    assert len(own_core_kinds(items)) == 3


def test_a_five_minute_session_keeps_two_core_items_with_a_return() -> None:
    items = compose(planner_input(returning=RETURNING), 5, SEED)
    assert roles(items) == ["warm_up", "core", "core", "close"]
    assert UUID(int=21) in [item.item_id for item in core(items)]


def test_a_return_item_already_in_the_session_is_skipped() -> None:
    same = SolvedItem(UUID(int=23), "user_game", WARM_UP.epd, ("a1a2",), at(90))
    items = compose(planner_input(returning=(same, *RETURNING)), 10, SEED)
    assert [item.item_id for item in core(items) if item.item_id] == [UUID(int=21)]


def test_without_games_every_item_is_a_puzzle() -> None:
    items = compose(planner_input(moves=(), game_ratings=()), 10, SEED)
    assert roles(items) == ["warm_up", "core", "core", "stretch", "core", "core", "close"]
    assert all(item.kind in ("puzzle", "review") for item in items)
    assert items[0].rating is not None and abs(items[0].rating - 999) <= 100


def test_without_puzzles_own_game_items_fill_the_core() -> None:
    items = compose(planner_input(puzzles=()), 10, SEED)
    assert roles(items) == ["warm_up", "core", "core", "core", "close"]
    assert all(item.source == "user_game" for item in core(items))


def test_without_solved_items_the_close_is_an_easy_puzzle() -> None:
    close = compose(planner_input(solved=()), 10, SEED)[-1]
    # 1000 and 900 are both within 100 of 959. 1000 is nearer in predicted success.
    assert (close.role, close.kind, close.rating) == ("close", "puzzle", 1000)


def test_with_nothing_the_session_is_empty() -> None:
    assert compose(PlannerInput(), 10, SEED) == []


def test_no_position_appears_twice() -> None:
    for minutes in (5, 10):
        epds = [item.epd for item in compose(planner_input(), minutes, SEED)]
        assert len(epds) == len(set(epds))


def test_used_puzzles_are_skipped() -> None:
    used = frozenset(puzzle.puzzle_id for puzzle in POOL if puzzle.rating == 1200)
    items = compose(planner_input(used_puzzle_ids=used), 10, SEED)
    assert not {item.puzzle_id for item in items} & used


def test_the_same_seed_gives_the_same_session() -> None:
    assert compose(planner_input(), 10, SEED) == compose(planner_input(), 10, SEED)


def test_a_different_seed_changes_the_puzzle_picks() -> None:
    picks = {
        tuple(item.puzzle_id for item in compose(planner_input(), 10, seed)) for seed in range(10)
    }
    assert len(picks) > 1


def test_only_5_and_10_minutes_are_known() -> None:
    with pytest.raises(ValueError, match="minutes"):
        compose(planner_input(), 15, SEED)


def own_core_kinds(items: list[PlannedItem]) -> list[str]:
    return sorted(item.kind for item in core(items) if item.source == "user_game")


# Every own-game source has items. Without a focus each source gives one.
MANY_MOVES = (WARM_UP, BETTER, BLUNDER, QUIET, *conversion_rows(4))
FOCUSES: tuple[Focus, ...] = ("conversion", "better_move", "which_blunder", "anything_here")


def test_without_focus_own_game_items_take_turns() -> None:
    items = compose(planner_input(moves=MANY_MOVES), 10, SEED)
    assert own_core_kinds(items) == ["better_move", "conversion", "which_blunder"]


def test_focus_takes_the_own_game_core_slots_first() -> None:
    items = compose(planner_input(moves=MANY_MOVES, focus="conversion"), 10, SEED)
    assert own_core_kinds(items) == ["conversion"] * 3
    assert len(core(items)) == 5


def test_focus_at_five_minutes_takes_the_one_own_game_slot() -> None:
    items = compose(planner_input(moves=MANY_MOVES, focus="anything_here"), 5, SEED)
    assert own_core_kinds(items) == ["anything_here"]


def test_other_sources_fill_when_the_focus_has_too_few_moves() -> None:
    # One anything-here move. Conversion and better move fill the rest, in round order.
    items = compose(planner_input(moves=MANY_MOVES, focus="anything_here"), 10, SEED)
    assert own_core_kinds(items) == ["anything_here", "better_move", "conversion"]


def test_without_puzzles_the_focus_fills_the_core_first() -> None:
    items = compose(planner_input(moves=MANY_MOVES, puzzles=(), focus="conversion"), 10, SEED)
    assert own_core_kinds(items) == ["conversion"] * 4


def test_focus_puzzles_prefer_the_focus_themes() -> None:
    # The quiet-move puzzle is within 100 of the core target but not among the closest 5.
    pool = puzzle_pool([900] * 3 + [1000] * 3 + [1200] * 8 + [1500] * 3 + [1250])
    quiet = replace(pool[-1], themes=("quietMove",))
    inputs = planner_input(puzzles=(*pool[:-1], quiet))

    def core_puzzles(focus: Focus | None) -> list[str | None]:
        items = compose(replace(inputs, focus=focus), 10, SEED)
        return [item.puzzle_id for item in items if item.role == "core" and item.kind == "puzzle"]

    assert core_puzzles("anything_here") == [quiet.puzzle_id]
    assert quiet.puzzle_id not in core_puzzles(None)


@pytest.mark.parametrize("focus", FOCUSES)
def test_focus_keeps_the_warm_up_and_the_close(focus: Focus) -> None:
    plain = compose(planner_input(moves=MANY_MOVES), 10, SEED)
    focused = compose(planner_input(moves=MANY_MOVES, focus=focus), 10, SEED)
    assert (focused[0], focused[-1]) == (plain[0], plain[-1])


def test_targets_match_the_session_rules() -> None:
    got = targets(1500, 0.85)
    core_target = target_rating(1500, 0.85)
    assert got.core == pytest.approx(core_target)
    assert got.stretch == pytest.approx(1500)
    assert got.warm_up == pytest.approx(core_target - 200)
    assert got.close == pytest.approx(core_target - 300)


# Success target arms (row G8 part 2)

WIDE_POOL = puzzle_pool(list(range(1000, 1600, 30)))


def core_puzzle_ratings(**overrides: Any) -> list[int]:
    items = compose(planner_input(moves=(), puzzles=WIDE_POOL, **overrides), 10, SEED)
    return [item.rating for item in items if item.role == "core" and item.rating is not None]


def test_a_higher_success_target_picks_easier_core_puzzles() -> None:
    easy = core_puzzle_ratings(success=0.9)
    hard = core_puzzle_ratings(success=0.7)
    assert len(easy) == len(hard) == 4
    assert max(easy) < min(hard)


@pytest.mark.parametrize(("offset", "success"), [(0.0, 0.8), (150.0, 0.9), (-100.0, 0.7)])
def test_core_puzzles_sit_near_the_target_of_the_stored_rating(
    offset: float, success: float
) -> None:
    target = target_rating(1500 + offset, success)
    ratings = core_puzzle_ratings(elo_offset=offset, success=success)
    assert all(abs(rating - target) <= 100 for rating in ratings)


# Golden session. Fixture user: 3 synthetic games, all as White. Game 1 is the newest.
# Rating: median of the newest 20 ratings is 1620, plus the stored offset 34, so 1654.
# Arm 80 %: core target 1413. Stretch target 1654 (50 %). Fx000 has a stored item rating
# of 1420, so the planner reads it as 1420, not its puzzle rating 1212.
# Focus themes from errors: hangingPiece 4, endgame 2, then defensiveMove, mateIn1, mateIn2.
# Hand check of each expected item, in order:
# 1. warm_up, better_move, game 1 ply 15. Game 1 errors with a forcing best move are
#    ply 11 (drop 5) and ply 15 (drop 13). The higher drop wins. Solution: best h3g5.
# 2. core, conversion, game 2 ply 21. Win chance 81 to 55, winning to a draw. Conversion
#    is the first source. Game 2 sorts before game 3 ply 9. Solution: best d5b6.
# 3. core, better_move, game 2 ply 13. Mistake, forcing best a3b4. Game 1 ply 15 is the
#    warm-up, so the source skips it.
# 4. stretch, puzzle Fx008 (1574, 61 %). Within 100 of 1654 and themed hangingPiece. Index 2.
# 5. core, which_blunder, game 1 ply 19. The first blunder. Solution: the played a2a4.
# 6. core, puzzle Fx006 (1442, 77 %). Themed and within 100 of 1413: Fx000 (79 %), Fx006,
#    Fx004 (84 %), Fx002 (87 %) and Fx007 (69 %). Fx003 is used. The seed picks among the 5.
#    Own-game items stop at 3, so one puzzle fills the 4 regular core items.
#    No two core neighbors share a kind, so the first order stands.
# 7. close, review, item ...0101. Its last solve (minute 400) is older than ...0100 (900).


def test_input_fixture_is_legal_chess() -> None:
    raw = json.loads((FIXTURES / "fixture_user_input.json").read_text())
    for move in raw["moves"]:
        board = chess.Board(move["epd"])
        assert board.is_valid()
        for uci in (move["move_uci"], move["best_move_uci"]):
            assert chess.Move.from_uci(uci) in board.legal_moves
    for puzzle in raw["puzzles"]:
        board = chess.Board(puzzle["fen"])
        assert board.is_valid()
        for uci in puzzle["moves"]:
            assert chess.Move.from_uci(uci) in board.legal_moves
            board.push_uci(uci)
    for solved in raw["solved"]:
        board = chess.Board(solved["epd"])
        assert chess.Move.from_uci(solved["solution_uci"][0]) in board.legal_moves


def test_golden_session() -> None:
    raw = json.loads((FIXTURES / "fixture_user_input.json").read_text())
    expected = json.loads((FIXTURES / "expected_session.json").read_text())
    items = compose(load_input(raw), raw["minutes"], raw["seed"])
    assert [dump_item(item) for item in items] == expected


def load_input(raw: dict[str, Any]) -> PlannerInput:
    return PlannerInput(
        moves=tuple(load_move(move) for move in raw["moves"]),
        game_ratings=tuple(raw["game_ratings"]),
        puzzles=tuple(
            PuzzleRow(
                p["puzzle_id"],
                p["fen"],
                tuple(p["moves"]),
                p["rating"],
                tuple(p["themes"]),
                p.get("elo"),
            )
            for p in raw["puzzles"]
        ),
        elo_offset=raw["elo_offset"],
        success=raw["success"],
        solved=tuple(
            SolvedItem(
                UUID(s["item_id"]),
                s["source"],
                s["epd"],
                tuple(s["solution_uci"]),
                at(s["minutes"]),
            )
            for s in raw["solved"]
        ),
        used_puzzle_ids=frozenset(raw["used_puzzle_ids"]),
    )


def load_move(move: dict[str, Any]) -> MoveRow:
    return MoveRow(
        game_id=UUID(move["game_id"]),
        played_at=at(move["minutes"]),
        ply=move["ply"],
        epd=move["epd"],
        move_uci=move["move_uci"],
        best_move_uci=move["best_move_uci"],
        eval_before=load_eval(move["eval_before"]),
        eval_after=load_eval(move["eval_after"]),
        error=move["error"],
        tags=tuple(move["tags"]),
    )


def load_eval(value: dict[str, int]) -> Eval:
    return Cp(value["cp"]) if "cp" in value else Mate(value["mate"])


def dump_item(item: PlannedItem) -> dict[str, Any]:
    raw = asdict(item)
    # The planner only carries the idea. The web port shares these fixtures and has none.
    assert raw.pop("slide_idea") is None
    for key in ("game_id", "item_id"):
        raw[key] = None if raw[key] is None else str(raw[key])
    for key in ("solution_uci", "themes"):
        raw[key] = list(raw[key])
    return raw


# The web port (web/lib/session/guest-plan.test.ts) reads the same guest_sessions.json.
GUEST_CASES = json.loads((FIXTURES / "guest_sessions.json").read_text())["cases"]


@pytest.mark.parametrize("case", GUEST_CASES, ids=[case["name"] for case in GUEST_CASES])
def test_guest_golden_sessions(case: dict[str, Any]) -> None:
    for move in case["moves"]:
        board = chess.Board(move["epd"])
        assert board.is_valid()
        for uci in (move["move_uci"], move["best_move_uci"]):
            assert chess.Move.from_uci(uci) in board.legal_moves
    inputs = PlannerInput(moves=tuple(load_move(move) for move in case["moves"]))
    items = compose(inputs, case["minutes"], seed=0)
    assert [guest_fields(item) for item in items] == case["expected"]


def guest_fields(item: PlannedItem) -> dict[str, Any]:
    return {
        "role": item.role,
        "kind": item.kind,
        "epd": item.epd,
        "solution_uci": list(item.solution_uci),
        "game_id": str(item.game_id),
        "ply": item.ply,
    }


# End on a solve, tomorrow's question (design row D18)

LEFT_OFF = PlannedItem(
    role="warm_up",
    kind="anything_here",
    source="user_game",
    epd="4k3/8/8/8/8/8/4P3/4K3 w - -",
    solution_uci=("e2e4",),
    item_id=UUID(int=99),
)


def test_a_left_off_item_opens_the_session_with_its_kind_and_id() -> None:
    items = compose(planner_input(left_off=LEFT_OFF), 10, SEED)

    assert items[0] == LEFT_OFF
    assert sum(item.epd == LEFT_OFF.epd for item in items) == 1


@pytest.mark.parametrize("success", SUCCESS_TARGETS)
def test_the_close_puzzle_is_a_likely_solve(success: float) -> None:
    close = targets(1500, success).close

    chance = predicted_success(puzzle_item_at(close), 1500)

    assert chance is not None and chance > 0.9


def test_without_a_close_item_the_likeliest_puzzle_ends_the_session() -> None:
    # Nothing within 400 of the close target 959, so no close item.
    pool = puzzle_pool([1400] * 4 + [1500] * 3)

    items = compose(planner_input(solved=(), puzzles=pool), 10, SEED)

    assert items[0].role == "warm_up"
    assert "close" not in roles(items)
    assert (items[-1].role, items[-1].kind, items[-1].rating) == ("core", "puzzle", 1400)


def test_without_a_close_item_or_a_rating_the_order_stays() -> None:
    items = compose(planner_input(solved=(), puzzles=()), 10, SEED)

    assert roles(items) == ["warm_up", "core", "core", "core"]


def puzzle_item_at(rating: float) -> PlannedItem:
    return PlannedItem(
        role="close",
        kind="puzzle",
        source="lichess_puzzle",
        epd="",
        solution_uci=(),
        rating=round(rating),
    )


# Row G9: siblings start with White moves 18 to 20, so no pool puzzle shares their position.
SIBLINGS = tuple(
    replace(puzzle, puzzle_id=f"s{index}")
    for index, puzzle in enumerate(puzzle_pool([1250] * 20)[17:])
)
SIBLING_EPDS = [puzzle_item(sibling).epd for sibling in SIBLINGS]


def due(*siblings: PuzzleRow, seed_epd: str = "", seed_puzzle: str | None = None) -> DueRetest:
    return DueRetest("fork", seed_epd, seed_puzzle, siblings)


def retest_ids(items: list[PlannedItem]) -> list[str | None]:
    return [item.puzzle_id for item in items if item.puzzle_id in {s.puzzle_id for s in SIBLINGS}]


def test_a_due_retest_takes_a_core_slot_after_the_return() -> None:
    inputs = planner_input(returning=RETURNING, retests=(due(*SIBLINGS),))

    items = compose(inputs, 5, SEED)

    assert roles(items) == ["warm_up", "core", "core", "close"]
    assert [(i.kind, i.item_id, i.puzzle_id) for i in core(items)] == [
        ("review", UUID(int=21), None),
        ("puzzle", None, "s0"),
    ]


def test_a_retest_keeps_the_ten_minute_core_at_five() -> None:
    inputs = planner_input(returning=RETURNING, retests=(due(*SIBLINGS),))

    items = compose(inputs, 10, SEED)

    assert roles(items) == ["warm_up", "core", "core", "stretch", "core", "core", "close"]
    assert retest_ids(items) == ["s0"]
    assert len(own_core_kinds(items)) == 2


def test_a_session_holds_at_most_one_retest() -> None:
    inputs = planner_input(retests=(due(SIBLINGS[0]), due(SIBLINGS[1], SIBLINGS[2])))

    assert retest_ids(compose(inputs, 10, SEED)) == ["s0"]


def test_the_seed_puzzle_is_never_the_retest() -> None:
    inputs = planner_input(retests=(due(*SIBLINGS, seed_puzzle="s0"),))

    assert retest_ids(compose(inputs, 10, SEED)) == ["s1"]


def test_a_sibling_on_the_seed_position_is_skipped() -> None:
    inputs = planner_input(retests=(due(*SIBLINGS, seed_epd=SIBLING_EPDS[0]),))

    assert retest_ids(compose(inputs, 10, SEED)) == ["s1"]


def test_a_sibling_already_in_the_session_is_skipped() -> None:
    same = SolvedItem(UUID(int=24), "lichess_puzzle", SIBLING_EPDS[0], ("a2a3",), at(90))
    used = frozenset({"s1"})
    inputs = planner_input(returning=(same,), used_puzzle_ids=used, retests=(due(*SIBLINGS),))

    items = compose(inputs, 10, SEED)

    assert retest_ids(items) == ["s2"]
    assert sum(item.epd == SIBLING_EPDS[0] for item in items) == 1


def test_the_next_card_fills_in_when_the_first_has_no_new_sibling() -> None:
    inputs = planner_input(retests=(due(SIBLINGS[0], seed_puzzle="s0"), due(SIBLINGS[1])))

    assert retest_ids(compose(inputs, 10, SEED)) == ["s1"]


def test_a_card_without_siblings_leaves_the_session_unchanged() -> None:
    for minutes in (5, 10):
        with_card = compose(planner_input(retests=(due(),)), minutes, SEED)
        assert with_card == compose(planner_input(), minutes, SEED)


# Slide items (c8 PR 4)

SLIDE = PlannedItem(
    role="core",
    kind="anything_here",
    source="user_game",
    epd="4k3/8/8/8/8/8/3P4/4K3 w - -",
    solution_uci=("d2d4",),
    game_id=GAME_B,
    ply=21,
)


def test_a_slide_item_takes_the_first_own_game_slot() -> None:
    items = compose(planner_input(slide=SLIDE), 10, SEED)
    own = [item for item in core(items) if item.source == "user_game"]
    assert SLIDE in own
    assert len(own) == 3


def test_a_five_minute_session_gives_its_one_own_game_slot_to_the_slide() -> None:
    items = compose(planner_input(slide=SLIDE), 5, SEED)
    assert [item for item in core(items) if item.source == "user_game"] == [SLIDE]


def test_a_slide_on_a_position_already_used_is_skipped() -> None:
    same = replace(SLIDE, epd=WARM_UP.epd)
    items = compose(planner_input(slide=same), 10, SEED)
    assert same not in items
    assert len({item.epd for item in items}) == len(items)


def test_a_slide_item_keeps_the_focus_slots_after_it() -> None:
    items = compose(planner_input(slide=SLIDE, focus="which_blunder"), 10, SEED)
    own = [item.kind for item in core(items) if item.source == "user_game"]
    assert SLIDE in core(items)
    assert own.count("which_blunder") == 1


# Item mix by slide share (c9 shape D, arm G15)

EVEN_MIX = SlideShare(games=10, slide_games=3, sudden_games=3)
SUDDEN_MIX = SlideShare(games=10, slide_games=1, sudden_games=9)


def positional_count(items: list[PlannedItem]) -> int:
    own = [item for item in core(items) if item.source == "user_game"]
    return sum(item == SLIDE or item.kind == "anything_here" for item in own)


def test_the_mix_gives_positional_sources_their_slot_count() -> None:
    for seed in range(20):
        items = compose(planner_input(moves=MANY_MOVES, slide=SLIDE, mix=EVEN_MIX), 10, seed)
        own = [item for item in core(items) if item.source == "user_game"]
        assert len(own) == 3
        assert positional_count(items) == positional_slots(3, 0.5, seed)


def test_a_sudden_loser_gets_mostly_tactical_items() -> None:
    for seed in range(20):
        items = compose(planner_input(moves=MANY_MOVES, slide=SLIDE, mix=SUDDEN_MIX), 10, seed)
        assert positional_count(items) == positional_slots(3, 0.15, seed)


def test_tactical_sources_fill_when_positional_ones_run_out() -> None:
    moves = tuple(move for move in MANY_MOVES if move != QUIET)
    for seed in range(20):
        items = compose(planner_input(moves=moves, mix=EVEN_MIX), 10, seed)
        own = [item for item in core(items) if item.source == "user_game"]
        assert len(own) == 3
        assert positional_count(items) == 0


def test_a_focus_wins_over_the_mix() -> None:
    focused = planner_input(moves=MANY_MOVES, slide=SLIDE, focus="conversion")
    assert compose(replace(focused, mix=EVEN_MIX), 10, SEED) == compose(focused, 10, SEED)


def test_the_mix_keeps_the_puzzle_picks() -> None:
    plain = planner_input(moves=MANY_MOVES, slide=SLIDE)
    mixed = compose(replace(plain, mix=EVEN_MIX), 10, SEED)
    puzzles = {item.epd for item in compose(plain, 10, SEED) if item.source == "lichess_puzzle"}
    assert puzzles == {item.epd for item in mixed if item.source == "lichess_puzzle"}
