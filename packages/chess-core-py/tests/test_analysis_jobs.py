import dataclasses

import chess
from fixture_data import read_fixture, read_text

from premove_chess import (
    DEFAULT_MIDDLEGAME_PLY,
    AnalysisJob,
    Color,
    Cp,
    Division,
    Game,
    LichessEvals,
    analysis_jobs,
    parse_games,
    user_color,
)

# The 50-game fixture is thibault's export.
USER = "thibault"
GAMES = parse_games(read_text("lichess-50.ndjson")).games
SUMMARY = read_fixture("lichess-50.summary.json")
EDGE = parse_games(read_text("edge-cases.ndjson"))


def jobs_for(game: Game) -> tuple[Color, list[AnalysisJob]]:
    color = user_color(game, USER)
    assert color is not None, f"{USER} did not play {game.id}"
    return color, analysis_jobs(game, color)


def test_starts_at_the_middlegame_ply() -> None:
    for game in GAMES:
        middle = game.division.middle
        if middle is None:
            continue
        color, jobs = jobs_for(game)
        assert all(job.ply >= middle for job in jobs)
        first = next((m for m in game.moves if m.ply >= middle and m.color == color), None)
        assert (jobs[0].ply if jobs else None) == (first.ply if first else None)


def test_starts_at_ply_20_when_lichess_sends_no_division() -> None:
    no_division = [g for g in GAMES if g.division.middle is None]
    assert no_division
    for game in no_division:
        _, jobs = jobs_for(game)
        assert all(job.ply >= DEFAULT_MIDDLEGAME_PLY for job in jobs)


def test_lists_only_the_users_moves_one_job_per_move() -> None:
    for game in GAMES:
        color, jobs = jobs_for(game)
        start = game.division.middle if game.division.middle is not None else DEFAULT_MIDDLEGAME_PLY
        expected = [m for m in game.moves if m.color == color and m.ply >= start]
        assert [j.ply for j in jobs] == [m.ply for m in expected]
        assert [j.uci for j in jobs] == [m.uci for m in expected]


def test_gives_no_jobs_for_a_game_that_ends_before_the_middlegame() -> None:
    game = next(g for g in EDGE.games if g.id == "noDivis")
    assert len(game.moves) < DEFAULT_MIDDLEGAME_PLY
    assert analysis_jobs(game, "white") == []


def test_sets_fen_after_to_the_next_moves_fen_before() -> None:
    for game in GAMES:
        for job in jobs_for(game)[1]:
            if job.ply + 1 < len(game.moves):
                assert job.fen_after == game.moves[job.ply + 1].fen_before


def test_plays_the_last_move_with_python_chess_for_its_fen_after() -> None:
    last_moves = []
    for game in GAMES:
        jobs = jobs_for(game)[1]
        if jobs and jobs[-1].ply == len(game.moves) - 1:
            last_moves.append(jobs[-1])
    assert last_moves
    for job in last_moves:
        board = chess.Board(job.fen_before)
        board.push_uci(job.uci)
        assert job.fen_after == board.fen()


def test_reuses_lichess_evals_before_and_after_the_move() -> None:
    for game in GAMES:
        for job in jobs_for(game)[1]:
            before = game.moves[job.ply - 1].eval_after
            after = game.moves[job.ply].eval_after
            if before is not None and after is not None:
                assert job.lichess == LichessEvals(before, after)
            else:
                assert job.lichess is None


def test_matches_the_summary_games_without_evals_need_the_engine_for_every_move() -> None:
    without_evals = {g["id"] for g in SUMMARY if g["evals"] == 0}
    assert len(without_evals) == 10
    for game in GAMES:
        jobs = jobs_for(game)[1]
        if game.id in without_evals:
            assert all(j.lichess is None for j in jobs)
        else:
            # Lichess sends no eval after a mating move, so only that move can need the engine.
            engine = [j for j in jobs if j.lichess is None]
            assert all(j.ply == len(game.moves) - 1 for j in engine)


def test_never_reads_the_last_move_as_the_move_before_ply_0() -> None:
    # Python moves[-1] is the last move. TypeScript moves[-1] is undefined.
    game = next(g for g in EDGE.games if g.id == "mateEva")
    moves = [dataclasses.replace(m, eval_after=Cp(10)) for m in game.moves]
    game = dataclasses.replace(game, division=Division(middle=0), moves=moves)
    jobs = analysis_jobs(game, "white")
    assert jobs[0].ply == 0
    assert jobs[0].lichess is None
