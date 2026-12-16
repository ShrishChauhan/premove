"""Tests for the public annotation labeller (G6f): cleaning, parsing, tagging, board checks."""

import io
import urllib.error

import chess
import chess.pgn
import pytest

from premove_ml.public_annotations import clean, commented, confirms, open_stream, rows_for, tags


def test_clean_strips_lichess_commands() -> None:
    assert clean("[%cal Ge2e4] Good  move\n[%clk 0:01:00]") == "Good move"
    assert clean("[%csl Rd5]") == ""


def _game(pgn: str) -> chess.pgn.Game:
    game = chess.pgn.read_game(io.StringIO(pgn))
    assert game is not None
    return game


def test_commented_walks_mainline_and_variations() -> None:
    game = _game(
        '[Event "x"]\n\n{ intro } 1. e4 { centre } e5 (1... c5 { [%cal Gc5d4] wing }) 2. Nf3 *'
    )
    found = [(b.fen(), m.uci(), t) for b, m, t in commented(game)]
    after_e4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"
    assert found == [
        (chess.STARTING_FEN, "e2e4", "centre"),
        (after_e4, "c7c5", "wing"),
    ]


def test_tags_whole_words_in_order() -> None:
    assert tags("The knight heads for the outpost on d5") == ["outpost"]
    assert tags("Rooks love the half-open file") == ["half_open_file"]
    assert tags("He takes the open c-file") == ["open_file"]
    assert tags("Prevents the break and eyes the isolated pawn") == [
        "threat_stopped",
        "lever",
        "isolated_pawn",
    ]
    assert tags("A breakthrough. Unstoppable.") == []
    assert tags("Mating attack! The rook reaches the 7th rank") == [
        "king_safety",
        "rook_on_seventh",
    ]


CASES = [
    ("outpost", "6k1/8/3p4/8/4P3/2N5/8/6K1 w - - 0 1", "c3d5", True),
    ("outpost", "6k1/2p5/3p4/8/4P3/2N5/8/6K1 w - - 0 1", "c3d5", False),
    ("open_file", "6k1/pp4pp/8/8/8/8/PP4PP/R5K1 w - - 0 1", "a1d1", True),
    ("open_file", "6k1/pp4pp/8/8/8/8/PP4PP/R5K1 w - - 0 1", "g1h1", False),
    ("half_open_file", "4k3/2p5/8/8/8/8/8/R3K3 w - - 0 1", "a1c1", True),
    ("half_open_file", "4k3/2p5/8/8/8/8/8/R3K3 w - - 0 1", "a1b1", False),
    ("lever", "4k3/8/8/4p3/8/8/3P4/4K3 w - - 0 1", "d2d4", True),
    ("lever", "4k3/8/8/4p3/8/8/3P4/4K3 w - - 0 1", "d2d3", False),
    ("isolated_pawn", "4k3/8/8/3p4/8/8/2P1N3/4K3 w - - 0 1", "e2f4", True),
    ("isolated_pawn", "4k3/8/8/3p4/8/8/2P1N3/4K3 w - - 0 1", "e2g3", False),
    ("passed_pawn", "4k3/8/8/8/8/8/P7/4K3 w - - 0 1", "a2a4", True),
    ("passed_pawn", "4k3/8/8/8/8/8/P7/4K3 w - - 0 1", "e1d1", False),
    ("rook_on_seventh", "6k1/pp4pp/8/8/8/8/PP4PP/3R2K1 w - - 0 1", "d1d7", True),
    ("rook_on_seventh", "6k1/pp4pp/8/8/8/8/PP4PP/3R2K1 w - - 0 1", "d1d6", False),
    ("threat_stopped", "4k3/8/8/8/3p4/4N3/8/4K3 w - - 0 1", "e3c4", True),
    ("threat_stopped", "4k3/8/8/8/3p4/4N3/8/4K3 w - - 0 1", "e1d1", False),
    ("king_safety", "6k1/5ppp/8/8/8/8/5PPP/3Q2K1 w - - 0 1", "d1d8", True),
    ("king_safety", "6k1/5ppp/8/8/8/8/5PPP/3Q2K1 w - - 0 1", "d1d2", False),
]


@pytest.mark.parametrize(("tag", "fen", "uci", "expected"), CASES)
def test_board_checks(tag: str, fen: str, uci: str, expected: bool) -> None:
    assert confirms(chess.Board(fen), chess.Move.from_uci(uci), tag) is expected


def test_rows_keep_confirmed_tags_and_no_text() -> None:
    pgn = (
        '[FEN "6k1/8/3p4/8/4P3/2N5/8/6K1 w - - 0 1"]\n[SetUp "1"]\n\n'
        "1. Nd5 { The outpost is strong and prevents nothing } *"
    )
    out = list(rows_for(_game(pgn), "abcd1234"))
    assert len(out) == 1
    row, text = out[0]
    assert set(row) == {"study", "fen", "move", "tag", "first", "phase"}
    assert (row["study"], row["move"], row["tag"], row["first"]) == (
        "abcd1234",
        "c3d5",
        "outpost",
        True,
    )
    assert "outpost" in text


def test_open_stream_waits_a_minute_after_429() -> None:
    calls: list[str] = []
    waits: list[float] = []

    def fake(url: str) -> io.BytesIO:
        calls.append(url)
        if len(calls) == 1:
            raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, None)  # type: ignore[arg-type]
        return io.BytesIO(b"ok")

    stream = open_stream("u", fake, waits.append)
    assert stream is not None and stream.read() == b"ok"
    assert waits == [60.0] and len(calls) == 2


def test_open_stream_returns_none_on_404() -> None:
    def fake(url: str) -> io.BytesIO:
        raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)  # type: ignore[arg-type]

    assert open_stream("u", fake, lambda s: None) is None
