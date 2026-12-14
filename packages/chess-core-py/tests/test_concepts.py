"""The concept detectors match the shared fixtures in packages/chess-core/fixtures/concepts.json.

Each case lists only the detectors it checks. The mirror test runs every case with colours swapped.
"""

import json
from collections.abc import Callable
from dataclasses import fields
from typing import Any

import chess
import pytest
from fixture_data import names, read_cases

from premove_chess import concepts as k

CASES = read_cases("concepts.json", "cases")

DETECTORS: dict[str, Callable[[chess.Board], list[Any]]] = {
    "isolated": k.isolated_pawns,
    "doubled": k.doubled_pawns,
    "passed": k.passed_pawns,
    "backward": k.backward_pawns,
    "openFiles": k.open_files,
    "halfOpenFiles": k.half_open_files,
    "usableOpenFiles": k.usable_open_files,
    "usableHalfOpenFiles": k.usable_half_open_files,
    "holes": k.holes,
    "outposts": k.outposts,
    "bishopPair": k.bishop_pair,
    "rooksOnSeventh": k.rooks_on_seventh,
    "rooksOnOpenFiles": k.rooks_on_open_files,
    "diagonals": k.open_diagonals,
    "routes": k.knight_routes,
    "levers": k.levers,
}
SQUARE_FIELDS = ("square", "to", "target")


def c(color: bool) -> str:
    return "w" if color else "b"


def as_json(value: Any) -> Any:
    """The fixture form: square names, file letters, `w` or `b`, piece letters."""
    if isinstance(value, bool):
        return c(value)
    if isinstance(value, int):
        return chess.FILE_NAMES[value]
    out: dict[str, Any] = {}
    for f in fields(value):
        raw = getattr(value, f.name)
        if f.name in SQUARE_FIELDS:
            out[f.name] = chess.square_name(raw)
        elif f.name == "color":
            out[f.name] = c(raw)
        elif f.name == "file":
            out[f.name] = chess.FILE_NAMES[raw]
        elif f.name == "piece":
            out[f.name] = chess.piece_symbol(raw) if raw else None
        else:
            out[f.name] = raw
    return out


def detect(board: chess.Board, key: str) -> list[Any]:
    return [as_json(x) for x in DETECTORS[key](board)]


def checked(case: dict[str, Any]) -> list[str]:
    keys = [key for key in case if key not in ("name", "fen", "note")]
    assert keys and set(keys) <= set(DETECTORS)
    return keys


def swap(color: str) -> str:
    return "b" if color == "w" else "w"


def mirror_square(name: str) -> str:
    return chess.square_name(chess.square_mirror(chess.parse_square(name)))


def flip(key: str, item: Any) -> Any:
    """The same fact on the mirrored board: ranks flip and colours swap. Files stay."""
    if key == "bishopPair":
        return swap(item)
    if key == "openFiles":
        return item
    out = dict(item)
    for name in SQUARE_FIELDS:
        if name in out:
            out[name] = mirror_square(out[name])
    out["color"] = swap(out["color"])
    if "rising" in out:
        out["rising"] = not out["rising"]
    return out


def ordered(items: list[Any]) -> list[str]:
    return sorted(json.dumps(x, sort_keys=True) for x in items)


@pytest.mark.parametrize("case", CASES, ids=names(CASES))
def test_python_port_matches_the_fixture(case: dict[str, Any]) -> None:
    board = chess.Board(case["fen"])
    for key in checked(case):
        assert detect(board, key) == case[key], key


@pytest.mark.parametrize("case", CASES, ids=[x["name"] for x in CASES])
def test_mirrored_board_gives_the_mirrored_facts(case: dict[str, Any]) -> None:
    board = chess.Board(case["fen"]).mirror()
    for key in checked(case):
        assert ordered(detect(board, key)) == ordered([flip(key, x) for x in case[key]]), key


REACH = read_cases("concepts.json", "reach")


def reach(board: chess.Board, case: dict[str, Any], color: bool, safe: bool = False) -> int | None:
    if "square" in case:
        return k.square_reach(board, color, chess.parse_square(case["square"]), safe=safe)
    return k.file_reach(board, color, chess.FILE_NAMES.index(case["file"]), safe=safe)


@pytest.mark.parametrize("case", REACH, ids=names(REACH))
def test_reach_matches_the_fixture(case: dict[str, Any]) -> None:
    color = case["color"] == "w"
    assert reach(chess.Board(case["fen"]), case, color) == case["reach"]


@pytest.mark.parametrize("case", REACH, ids=[x["name"] for x in REACH])
def test_mirrored_board_gives_the_same_reach(case: dict[str, Any]) -> None:
    mirrored = dict(case)
    if "square" in case:
        mirrored["square"] = mirror_square(case["square"])
    board = chess.Board(case["fen"]).mirror()
    assert reach(board, mirrored, case["color"] != "w") == case["reach"]


SEE = read_cases("concepts.json", "see")
SAFE = read_cases("concepts.json", "safe_reach")


@pytest.mark.parametrize("case", SEE, ids=names(SEE))
def test_see_matches_the_fixture(case: dict[str, Any]) -> None:
    board = chess.Board(case["fen"])
    assert k.see(board, chess.parse_square(case["square"]), case["color"] == "w") == case["see"]
    mirrored = mirror_square(case["square"])
    assert k.see(board.mirror(), chess.parse_square(mirrored), case["color"] != "w") == case["see"]


@pytest.mark.parametrize("case", SAFE, ids=names(SAFE))
def test_safe_reach_matches_the_fixture(case: dict[str, Any]) -> None:
    board, color = chess.Board(case["fen"]), case["color"] == "w"
    assert reach(board, case, color) == case["reach"]
    assert reach(board, case, color, safe=True) == case["safe_reach"]
    mirrored = dict(case)
    if "square" in case:
        mirrored["square"] = mirror_square(case["square"])
    assert reach(board.mirror(), mirrored, not color, safe=True) == case["safe_reach"]


def test_safe_knight_route_needs_a_safe_step() -> None:
    # The only route to the d5 outpost steps on c3, where the f6 bishop takes for free.
    board = chess.Board("4k3/8/5b2/8/4P3/8/8/1N2K3 w - - 0 1")
    route = k.Route(chess.B1, chess.C3, chess.D5, chess.WHITE)
    assert k.knight_routes(board) == [route]
    assert k.knight_routes(board, safe=True) == []


def test_safe_usable_file_needs_a_safe_square() -> None:
    # The rook reaches the d-file only on d3, where the e5 knight takes it.
    board = chess.Board("k7/8/8/4n3/8/7R/8/K7 w - - 0 1")
    assert k.SideFile(3, chess.WHITE) in k.usable_open_files(board)
    assert k.SideFile(3, chess.WHITE) not in k.usable_open_files(board, safe=True)


KING = read_cases("concepts.json", "king")
KING_REACH = [x for x in KING if "reach" in x]
KING_ROUTES = [x for x in KING if "routes" in x]


@pytest.mark.parametrize("case", KING_REACH, ids=names(KING_REACH))
def test_king_reach_matches_the_fixture(case: dict[str, Any]) -> None:
    board, color = chess.Board(case["fen"]), case["color"] == "w"
    assert k.king_reach(board, color, chess.parse_square(case["square"])) == case["reach"]
    mirrored = chess.parse_square(mirror_square(case["square"]))
    assert k.king_reach(board.mirror(), not color, mirrored) == case["reach"]


@pytest.mark.parametrize("case", KING_ROUTES, ids=names(KING_ROUTES))
def test_king_routes_match_the_fixture(case: dict[str, Any]) -> None:
    board = chess.Board(case["fen"])
    assert [as_json(x) for x in k.king_routes(board)] == case["routes"]
    mirrored = [as_json(x) for x in k.king_routes(board.mirror())]
    assert ordered(mirrored) == ordered([flip("routes", x) for x in case["routes"]])


def test_entry_squares_touch_an_enemy_pawn_or_hole() -> None:
    # d5 is next to c5 and is a Black hole. b6, c6 and d6 are five king moves away.
    board = chess.Board("8/8/8/2p5/8/8/8/K6k w - - 0 1")
    assert k.entry_squares(board, chess.WHITE) == [chess.B5, chess.C5, chess.D5]
    assert k.entry_squares(board, chess.BLACK) == []


def test_king_already_on_its_entry_square_has_reach_zero() -> None:
    board = chess.Board("8/8/8/2p5/2K5/8/8/7k w - - 0 1")
    assert k.king_reach(board, chess.WHITE, chess.C4) == 0
    assert k.king_reach(board, chess.WHITE, chess.C5) == 1


def test_rim_outposts_sort_last() -> None:
    board = chess.Board("4k3/2p5/8/N7/1P6/8/8/4K3 w - - 0 1")
    assert [o.square for o in k.outposts(board)] == [chess.C5, chess.A5]


def test_rook_on_an_outpost_has_no_piece() -> None:
    board = chess.Board("4k3/2p5/8/R7/1P6/8/8/4K2N w - - 0 1")
    assert k.outposts(board)[-1] == k.Outpost(chess.A5, chess.WHITE, None, rim=True)


def test_enemy_knight_on_an_outpost_square_is_not_named() -> None:
    board = chess.Board("4k3/2p5/8/n7/1P6/8/8/4K2N w - - 0 1")
    assert k.outposts(board)[-1].piece is None


def test_sparse_endgame_counts_pawns_and_pieces() -> None:
    assert not k.sparse_endgame(chess.Board())
    assert k.sparse_endgame(chess.Board("3qk3/pppp4/8/8/8/8/PP6/3QK3 w - - 0 1"))
    assert k.few_pieces(chess.Board("r3k1n1/pppppppp/8/8/8/8/PPPPPPPP/R3KB2 w - - 0 1"))
    assert not k.few_pieces(chess.Board("r3kbn1/pppppppp/8/8/8/8/PPPPPPPP/R3KB2 w - - 0 1"))
    assert k.few_pieces(
        chess.Board("r3kbn1/pppppppp/8/8/8/8/PPPPPPPP/R3KB2 w - - 0 1"), 2, either=True
    )
