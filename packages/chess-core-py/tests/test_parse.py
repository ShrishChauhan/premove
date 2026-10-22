import json
import re
from dataclasses import dataclass

import chess
import pytest
from fixture_data import FIXTURES, js_round, read_fixture, read_text

from premove_chess import Cp, Eval, Game, Mate, SkippedGame, SkipReason, parse_games

REAL = read_text("lichess-50.ndjson")
RAW_GAMES = [json.loads(line) for line in REAL.strip().split("\n")]
REAL_RESULT = parse_games(REAL)
GAMES = REAL_RESULT.games
EDGE = parse_games(read_text("edge-cases.ndjson"))


def edge_game(game_id: str) -> Game:
    for game in EDGE.games:
        if game.id == game_id:
            return game
    raise AssertionError(f"edge case {game_id} did not parse")


def division_dict(game: Game) -> dict[str, int]:
    """The division as Lichess sends it: missing values have no key."""
    values = {"middle": game.division.middle, "end": game.division.end}
    return {key: value for key, value in values.items() if value is not None}


def test_js_round_rounds_halves_up() -> None:
    assert js_round(598.5) == 599
    assert js_round(599.5) == 600
    assert js_round(-0.5) == 0
    assert js_round(2.4) == 2


class TestFiftyGameFixture:
    def test_parses_all_50_games(self) -> None:
        assert REAL_RESULT.skipped == []
        assert len(GAMES) == 50

    def test_gives_one_move_per_san_token(self) -> None:
        for game, raw in zip(GAMES, RAW_GAMES, strict=True):
            assert " ".join(m.san for m in game.moves) == raw["moves"]

    def test_starts_the_clocks_at_the_initial_time_on_plies_0_and_1(self) -> None:
        for game in GAMES:
            if game.clock is None:
                continue
            slack = game.clock.increment_cs + 100
            for move in game.moves[:2]:
                assert move.clock_after_cs is not None
                assert abs(move.clock_after_cs - game.clock.initial_cs) <= slack

    def test_gives_every_move_a_clock(self) -> None:
        for game in GAMES:
            assert all(m.clock_after_cs is not None for m in game.moves)

    def test_passes_division_values_through_unchanged(self) -> None:
        for game, raw in zip(GAMES, RAW_GAMES, strict=True):
            assert division_dict(game) == raw.get("division", {})

    def test_chains_fen_before_from_the_start_position_through_each_san(self) -> None:
        for game in GAMES:
            board = chess.Board()
            for move in game.moves:
                assert move.fen_before == board.fen()
                board.push_san(move.san)

    def test_matches_the_summary_fixture(self) -> None:
        summary = [
            {
                "id": g.id,
                "plies": len(g.moves),
                "clocks": sum(m.clock_after_cs is not None for m in g.moves),
                "evals": sum(m.eval_after is not None for m in g.moves),
                "division": division_dict(g),
            }
            for g in GAMES
        ]
        assert summary == read_fixture("lichess-50.summary.json")


@dataclass
class PgnMove:
    san: str
    seconds: int
    eval_after: Eval | None


def pgn_moves(pgn: str) -> list[PgnMove]:
    """Reads each "{ [%eval 0.18] [%clk 0:10:00] }" comment. PGN clocks are rounded to seconds."""
    movetext = re.sub(r"\d+\.(\.\.)? ", "", pgn[pgn.rindex("]\n") + 2 :])
    moves = []
    for san, comment in re.findall(r"(\S+)\s*\{([^}]*)\}", movetext):
        clk = re.search(r"\[%clk (\d+):(\d+):(\d+)\]", comment)
        assert clk is not None
        seconds = int(clk[1]) * 3600 + int(clk[2]) * 60 + int(clk[3])
        ev = re.search(r"\[%eval ([^\]]+)\]", comment)
        eval_after: Eval | None = None
        if ev is not None:
            text = ev[1]
            eval_after = (
                Mate(int(text[1:])) if text.startswith("#") else Cp(js_round(float(text) * 100))
            )
        moves.append(PgnMove(san, seconds, eval_after))
    return moves


class TestPgnExport:
    files = sorted((FIXTURES / "pgn").glob("*.pgn"))

    def test_has_5_games_to_compare(self) -> None:
        assert len(self.files) == 5

    def test_clocks_and_evals_match_the_pgn_export(self) -> None:
        for file in self.files:
            game = next(g for g in GAMES if g.id == file.stem)
            pgn = pgn_moves(file.read_text(encoding="utf-8"))
            assert len(pgn) == len(game.moves)
            last = len(game.moves)
            for ply in [0, 1, 2, last - 3, last - 2, last - 1]:
                move, expected = game.moves[ply], pgn[ply]
                assert move.san == expected.san
                assert move.clock_after_cs is not None
                assert js_round(move.clock_after_cs / 100) == expected.seconds
                assert move.eval_after == expected.eval_after


class TestEdgeCases:
    def test_parses_a_game_with_no_division_into_an_empty_division(self) -> None:
        assert division_dict(edge_game("noDivis")) == {}

    def test_parses_a_correspondence_game_with_no_clocks(self) -> None:
        game = edge_game("corresp")
        assert game.clock is None
        assert all(m.clock_after_cs is None for m in game.moves)

    def test_reads_mate_evals_and_no_eval_after_the_mating_move(self) -> None:
        moves = edge_game("mateEva").moves
        assert moves[0].eval_after == Cp(-10)
        assert moves[1].eval_after == Mate(-3)
        assert moves[2].eval_after == Mate(-1)
        assert moves[3].eval_after is None

    def test_reads_the_clock_settings_in_centiseconds(self) -> None:
        clock = edge_game("noDivis").clock
        assert clock is not None
        assert (clock.initial_cs, clock.increment_cs) == (18000, 200)

    @pytest.mark.parametrize(
        ("game_id", "reason"),
        [
            ("chess96", "variant"),
            ("fromPos", "from-position"),
            ("illegal", "illegal-move"),
            ("noMoves", "no-moves"),
        ],
    )
    def test_skips_with_reason(self, game_id: str, reason: SkipReason) -> None:
        assert SkippedGame(id=game_id, reason=reason) in EDGE.skipped

    def test_skips_a_line_with_no_id_as_missing_fields(self) -> None:
        assert SkippedGame(reason="missing-fields") in EDGE.skipped

    def test_skips_a_line_that_is_not_json_and_ignores_blank_lines(self) -> None:
        assert SkippedGame(reason="not-json") in EDGE.skipped
        assert len(EDGE.games) + len(EDGE.skipped) == 13

    @pytest.mark.parametrize(
        ("game_id", "ply", "uci"),
        [
            ("castleK", 6, "e1g1"),
            ("castleK", 7, "e8g8"),
            ("castleQ", 8, "e1c1"),
            ("castleQ", 9, "e8c8"),
            ("promote", 8, "h7h8q"),
            ("enPassa", 4, "e5d6"),
        ],
    )
    def test_gives_the_uci(self, game_id: str, ply: int, uci: str) -> None:
        assert edge_game(game_id).moves[ply].uci == uci
