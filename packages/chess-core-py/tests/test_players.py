from fixture_data import read_text

from premove_chess import Game, Player, parse_games, user_color

GAMES = parse_games(read_text("edge-cases.ndjson")).games


def game(game_id: str) -> Game:
    return next(g for g in GAMES if g.id == game_id)


def test_finds_the_users_color_in_any_letter_case() -> None:
    assert user_color(game("mateEva"), "ALICE") == "white"
    assert user_color(game("mateEva"), "Bob") == "black"


def test_returns_none_for_a_user_who_did_not_play() -> None:
    assert user_color(game("mateEva"), "carol") is None


def test_handles_an_anonymous_or_ai_opponent() -> None:
    assert user_color(game("noDivis"), "alice") == "white"
    assert game("noDivis").players.black == Player(ai_level=3)
    assert user_color(game("corresp"), "bob") == "black"
    assert game("corresp").players.white == Player()
