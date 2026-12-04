"""Chess.com parser tests. They read the same fixtures as `chesscom.test.ts`."""

import json
from typing import Any

import pytest
from fixture_data import names, read_fixture

from premove_chess import (
    Game,
    SkippedGame,
    clock_bucket,
    parse_chesscom_game,
    time_left_cs,
    time_spent_cs,
    time_use,
)

RAWS: list[dict[str, Any]] = read_fixture("chesscom/games.json")["games"]
CASES: list[dict[str, Any]] = read_fixture("chesscom/expected.json")["cases"]
START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


def raw_for(case: dict[str, Any]) -> dict[str, Any]:
    """The raw game of a case: by uuid, or by url when the game has no uuid."""
    for raw in RAWS:
        if ("id" in case and raw.get("uuid") == case["id"]) or (
            "id" not in case and raw["url"] == case["url"]
        ):
            return raw
    raise AssertionError(f"no raw game for {case['name']}")


def parsed(name: str) -> Game:
    case = next(c for c in CASES if c["name"] == name)
    result = parse_chesscom_game(raw_for(case))
    assert isinstance(result, Game), result
    return result


def test_has_one_case_per_raw_game() -> None:
    assert len({id(raw_for(case)) for case in CASES}) == len(RAWS)
    assert len({case["name"] for case in CASES}) == len(CASES)


@pytest.mark.parametrize("case", CASES, ids=names(CASES))
def test_fixture_case(case: dict[str, Any]) -> None:
    result = parse_chesscom_game(raw_for(case))
    if "skip" in case:
        assert result == SkippedGame(reason=case["skip"], id=case.get("id"))
        return
    assert isinstance(result, Game), result
    want = case["game"]
    assert result.id == case["id"]
    assert result.rated == want["rated"]
    assert result.speed == want["speed"]
    assert result.perf == want["perf"]
    assert result.created_at == want["createdAt"]
    assert result.status == want["status"]
    assert result.winner == want["winner"]
    for color in ("white", "black"):
        player = getattr(result.players, color)
        assert {
            "userId": player.user_id,
            "name": player.name,
            "rating": player.rating,
        } == want["players"][color]
        assert player.ai_level is None
    clock = want["clock"]
    if clock is None:
        assert result.clock is None
    else:
        assert result.clock is not None
        assert (result.clock.initial_cs, result.clock.increment_cs) == (
            clock["initialCs"],
            clock["incrementCs"],
        )
    assert result.opening is None
    assert result.division.middle is None and result.division.end is None
    assert [m.san for m in result.moves] == want["san"]
    assert [m.uci for m in result.moves] == want["uci"]
    assert [m.ply for m in result.moves] == list(range(len(want["san"])))
    clocks = want["clocksCs"] or [None] * len(want["san"])
    assert [m.clock_after_cs for m in result.moves] == clocks
    assert "accurac" not in json.dumps(repr(result))


def test_keeps_a_clock_on_every_ply_of_a_repeated_position() -> None:
    game = parsed("threefold-repetition")
    assert game.moves[0].fen_before.split()[:4] == game.moves[4].fen_before.split()[:4]
    assert all(m.clock_after_cs is not None for m in game.moves)
    assert game.moves[0].clock_after_cs != game.moves[4].clock_after_cs


def test_reads_tenths_of_a_second_as_exact_centiseconds() -> None:
    assert parsed("blitz-increment-mate").moves[2].clock_after_cs == 17990


def test_chains_fen_before_through_each_move() -> None:
    game = parsed("rapid-promotion")
    assert game.moves[0].fen_before == START
    assert game.moves[8].uci == "b7a8q"


def test_skips_input_that_is_not_a_game_object() -> None:
    assert parse_chesscom_game(None) == SkippedGame(reason="missing-fields")
    assert parse_chesscom_game({"uuid": "u1"}) == SkippedGame(reason="missing-fields", id="u1")


def test_reads_comments_nags_and_annotation_marks() -> None:
    game = parse_chesscom_game(
        {
            "uuid": "u2",
            "rules": "chess",
            "time_control": "60",
            "time_class": "bullet",
            "pgn": '[Event "x"]\n\n1. e4! $1 {[%clk 0:00:59]} { a note } '
            "1... e5?! {[%clk 0:00:58.5]} *",
            "white": {"username": "A", "result": "win"},
            "black": {"username": "B", "result": "resigned"},
        }
    )
    assert isinstance(game, Game), game
    assert [(m.san, m.clock_after_cs) for m in game.moves] == [("e4", 5900), ("e5", 5850)]


def test_a_daily_game_gives_no_time_data_never_zero() -> None:
    game = parsed("daily-resign")
    for move in game.moves:
        assert time_left_cs(game, move.ply) is None
        assert time_spent_cs(game, move.ply) is None
        assert clock_bucket(game, move.ply) is None
        assert time_use(game, move.ply, "critical") is None
        assert time_use(game, move.ply, "flexible") is None


# Chess.com adds the increment on every move, the first included. Real 3+1 games
# read base plus increment on both clocks after move 1 (Cowork, 2026-12-05).
def test_chesscom_adds_the_increment_on_each_sides_first_move() -> None:
    game = parsed("blitz-increment-mate")
    assert game.provider == "chesscom"
    # 18000 + 200 - 18190 and 18000 + 200 - 18150.
    assert time_spent_cs(game, 0) == 10
    assert time_spent_cs(game, 1) == 50
    # 18190 + 200 - 17990.
    assert time_spent_cs(game, 2) == 400
