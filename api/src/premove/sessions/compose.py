"""The rule planner: one user's inputs in, one ordered session out. No database code."""

import random
from collections.abc import Sequence
from dataclasses import dataclass, replace
from itertools import pairwise, permutations

from premove.sessions.candidates import (
    anything_here,
    better_moves,
    conversion_misses,
    last_game_moment,
    puzzle_item,
    which_blunders,
)
from premove.sessions.difficulty import pick_puzzle, target_rating, user_rating
from premove.sessions.slide_mix import positional_slots
from premove.sessions.themes import puzzle_themes
from premove.sessions.types import Kind, PlannedItem, PlannerInput, Role, SolvedItem

CORE_COUNT = {10: 5, 5: 2}
"""Core items per session length, the stretch item included."""

OWN_GAME_MAX = {10: 3, 5: 1}
"""Own-game core items per session length. Puzzles fill the rest."""

STRETCH_SUCCESS = 0.5
"""The stretch puzzle aims at this success chance."""

WARM_UP_EASIER = 200
"""The warm-up puzzle is this much below the core target."""

CLOSE_EASIER = 300
"""The close puzzle is this much below the core target. Sessions end on a win."""

STRETCH_INDEX = 2
"""The stretch item's place in the core. Mid-core, never last."""


@dataclass(frozen=True, slots=True)
class Targets:
    """Puzzle target ratings for each role of a session."""

    warm_up: float
    core: float
    stretch: float
    close: float


def targets(user: float, success: float) -> Targets:
    """Gives the puzzle target ratings that `compose` uses for a user rating.

    The store fetches its puzzle pool near these targets.

    Args:
        user: The user's rating.
        success: The core success target, the user's G8 arm.

    Returns:
        The targets. Core aims at `success`, stretch at 50 %.
    """
    core = target_rating(user, success)
    return Targets(
        warm_up=core - WARM_UP_EASIER,
        core=core,
        stretch=target_rating(user, STRETCH_SUCCESS),
        close=core - CLOSE_EASIER,
    )


def compose(inputs: PlannerInput, minutes: int, seed: int) -> list[PlannedItem]:
    """Plans one session: warm-up, core (with the stretch item at 10 minutes), close.

    The same inputs and seed always give the same session. No position appears twice.
    Own-game core items come one per source per round: conversion miss, better move,
    which blunder, anything here. With a focus, the focus source takes those slots first
    and core puzzles prefer the focus themes. Puzzles fill the rest of the core. When
    puzzles run out, own-game items fill. When both run out, the session is shorter. An item
    due to return after hint step 3 takes one core slot ahead of the puzzles. Then one due
    re-test takes a slot with a sibling puzzle (row G9). Own-game slots shrink to fit. A slide
    item (c8 PR 4) takes the first own-game slot. With a slide share and no focus (c9 shape D),
    positional sources (the slide item, then anything here) take their share of the own-game
    slots and tactical sources the rest. Either side fills when the other runs out. A left-off
    item from the last end card opens the session (design row D18). With no close item, the
    likeliest core puzzle moves to the end, so the session still ends on a likely solve.
    Each puzzle is the one whose predicted success is nearest its role's target (row G8).

    Args:
        inputs: The user's planner inputs.
        minutes: The session length, 5 or 10.
        seed: Seeds every random choice.

    Returns:
        The items in play order.

    Raises:
        ValueError: The length is not 5 or 10 minutes.
    """
    if minutes not in CORE_COUNT:
        raise ValueError(f"Session length must be 5 or 10 minutes, not {minutes}.")
    estimate = user_rating(inputs.game_ratings, inputs.elo_offset)
    plan = _Planner(inputs, estimate, random.Random(seed))
    target = targets(estimate, inputs.success)
    themes = puzzle_themes(inputs.moves, inputs.focus)

    warm_up = plan.claim(inputs.left_off)
    if warm_up is None:
        warm_up = plan.claim(last_game_moment(inputs.moves))
    if warm_up is None:
        warm_up = plan.puzzle(target.warm_up, ())

    with_stretch = minutes == 10
    regular_count = CORE_COUNT[minutes] - int(with_stretch)
    by_kind: dict[Kind, list[PlannedItem]] = {
        "conversion": conversion_misses(inputs.moves),
        "better_move": better_moves(inputs.moves),
        "which_blunder": which_blunders(inputs.moves),
        "anything_here": anything_here(inputs.moves),
    }
    sources = list(by_kind.values())
    first = (plan.returning_item(), plan.retest_item())
    regular = [item for item in first if item is not None]
    own_max = min(OWN_GAME_MAX[minutes], regular_count - len(regular))
    own: list[PlannedItem] = []
    fraction = None if inputs.mix is None or inputs.focus else inputs.mix.positional
    if fraction is not None:
        positional = [[] if inputs.slide is None else [inputs.slide], by_kind["anything_here"]]
        tactical = [by_kind[kind] for kind in ("conversion", "better_move", "which_blunder")]
        own.extend(plan.own_items(positional, positional_slots(own_max, fraction, seed)))
        own.extend(plan.own_items(tactical, own_max - len(own)))
        own.extend(plan.own_items(positional, own_max - len(own)))
    else:
        slide = plan.claim(inputs.slide) if own_max > 0 else None
        if slide is not None:
            own.append(slide)
        if inputs.focus is not None:
            focus_source = by_kind.pop(inputs.focus)
            own.extend(plan.own_items([focus_source], own_max - len(own)))
            sources = [focus_source, *by_kind.values()]
        own.extend(plan.own_items(sources, own_max - len(own)))
    regular.extend(own)
    while len(regular) < regular_count:
        puzzle = plan.puzzle(target.core, themes)
        if puzzle is None:
            regular.extend(plan.own_items(sources, regular_count - len(regular)))
            break
        regular.append(puzzle)

    stretch = None
    if with_stretch and regular:
        stretch = plan.puzzle(target.stretch, themes)

    close = plan.solved_item()
    if close is None:
        close = plan.puzzle(target.close, ())

    session = [
        _with_role(warm_up, "warm_up"),
        *_arrange(regular, _with_role(stretch, "stretch")),
        _with_role(close, "close"),
    ]
    items = [item for item in session if item is not None]
    return items if close is not None else _end_on_likely_solve(items, estimate)


def predicted_success(item: PlannedItem, estimate: float) -> float | None:
    """The Elo chance that the user solves the item. None without a rating, as own-game items."""
    if item.rating is None:
        return None
    return 1 / (1 + 10 ** ((item.rating - estimate) / 400))


def _end_on_likely_solve(items: list[PlannedItem], estimate: float) -> list[PlannedItem]:
    """With no close item, moves the core item the user most likely solves to the end (D18).

    The warm-up and the stretch item stay. With no known chance the order stays.
    """
    known = [
        (chance, -index)
        for index, item in enumerate(items)
        if item.role == "core" and (chance := predicted_success(item, estimate)) is not None
    ]
    if not known:
        return items
    index = -max(known)[1]
    return [*items[:index], *items[index + 1 :], items[index]]


class _Planner:
    """Holds the seeded random source and what the session already uses."""

    def __init__(self, inputs: PlannerInput, user: float, rng: random.Random) -> None:
        self.inputs = inputs
        self.user = user
        self.rng = rng
        self.used_puzzles = set(inputs.used_puzzle_ids)
        self.used_epds: set[str] = set()

    def claim(self, item: PlannedItem | None) -> PlannedItem | None:
        """Takes the item unless its position is already in the session."""
        if item is None or item.epd in self.used_epds:
            return None
        self.used_epds.add(item.epd)
        return item

    def puzzle(self, target: float, themes: Sequence[str]) -> PlannedItem | None:
        """Takes the next unused puzzle near the target, or None when the pool runs out."""
        while True:
            row = pick_puzzle(
                self.inputs.puzzles, self.user, target, themes, self.used_puzzles, self.rng
            )
            if row is None:
                return None
            self.used_puzzles.add(row.puzzle_id)
            item = self.claim(puzzle_item(row))
            if item is not None:
                return item

    def own_items(self, sources: list[list[PlannedItem]], limit: int) -> list[PlannedItem]:
        """Takes up to `limit` items, one per source per round. Consumes the sources."""
        taken: list[PlannedItem] = []
        while len(taken) < limit and any(sources):
            for source in sources:
                while source and len(taken) < limit:
                    item = self.claim(source.pop(0))
                    if item is not None:
                        taken.append(item)
                        break
        return taken

    def returning_item(self) -> PlannedItem | None:
        """Takes the first item due to return as a core review, or None."""
        for due in self.inputs.returning:
            item = self.claim(_review(due, "core"))
            if item is not None:
                return item
        return None

    def retest_item(self) -> PlannedItem | None:
        """Takes one sibling of the earliest due card that has a usable one, or None (row G9).

        A sibling is skipped when it is the seed puzzle, shows the seed's position, or its
        puzzle or position is already used. So a re-test never repeats the missed board.
        """
        for due in self.inputs.retests:
            for row in due.siblings:
                if row.puzzle_id in self.used_puzzles or row.puzzle_id == due.seed_puzzle_id:
                    continue
                item = puzzle_item(row)
                if item.epd != due.seed_epd and self.claim(item) is not None:
                    self.used_puzzles.add(row.puzzle_id)
                    return item
        return None

    def solved_item(self) -> PlannedItem | None:
        """Takes the solved item with the oldest last solve, ties by item id."""
        for solved in sorted(self.inputs.solved, key=lambda s: (s.last_solved_at, s.item_id)):
            item = self.claim(_review(solved, "close"))
            if item is not None:
                return item
        return None


def _review(solved: SolvedItem, role: Role) -> PlannedItem:
    return PlannedItem(
        role=role,
        kind="review",
        source=solved.source,
        epd=solved.epd,
        solution_uci=solved.solution_uci,
        item_id=solved.item_id,
    )


def _with_role(item: PlannedItem | None, role: Role) -> PlannedItem | None:
    return None if item is None else replace(item, role=role)


def _arrange(regular: list[PlannedItem], stretch: PlannedItem | None) -> list[PlannedItem]:
    """Orders the core so no two neighbors share a kind when another order allows it.

    The stretch item stays at core index 2, or earlier in a short core, and never last.
    The core holds at most 4 regular items, so trying every order is cheap. The first
    order with the fewest equal neighbors wins, so the result is deterministic.
    """
    best: list[PlannedItem] = []
    best_cost = -1
    for order in permutations(regular):
        core = list(order)
        if stretch is not None:
            core.insert(min(STRETCH_INDEX, len(core) - 1), stretch)
        cost = sum(first.kind == second.kind for first, second in pairwise(core))
        if best_cost < 0 or cost < best_cost:
            best, best_cost = core, cost
        if cost == 0:
            break
    return best
