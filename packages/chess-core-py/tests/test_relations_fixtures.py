"""The Python relations match the shared fixtures in packages/chess-core/fixtures/relations.json.

The TypeScript port reads the same file (`relations.test.ts`), so both ports agree.
"""

from typing import Any

import chess
import pytest
from fixture_data import read_fixture

from premove_chess import relations as r

CASES: list[dict[str, Any]] = read_fixture("relations.json")["cases"]


def n(square: int) -> str:
    return chess.square_name(square)


def c(color: bool) -> str:
    return "w" if color else "b"


@pytest.mark.parametrize("case", CASES, ids=[x["name"] for x in CASES])
def test_python_port_matches_the_fixture(case: dict[str, Any]) -> None:
    b = chess.Board(case["fen"])
    assert [
        {
            "square": n(h.square),
            "piece": chess.piece_symbol(h.piece),
            "color": c(h.color),
            "gain": h.gain,
        }
        for h in r.hanging(b)
    ] == case["hanging"]
    assert {
        c(col): [n(h.square) for h in r.threatened(b, col)] for col in (chess.WHITE, chess.BLACK)
    } == case["threatened"]
    assert {n(s): r.win(b, s) for s in chess.SQUARES if r.win(b, s)} == case["win"]
    assert [
        {"pinner": n(p.pinner), "pinned": n(p.pinned), "behind": n(p.behind), "color": c(p.color)}
        for p in r.pins(b)
    ] == case["pins"]
    assert [
        {"square": n(f.square), "targets": [n(t) for t in f.targets], "color": c(f.color)}
        for f in r.forks(b)
    ] == case["forks"]
    assert [
        {"slider": n(k.slider), "front": n(k.front), "behind": n(k.behind), "color": c(k.color)}
        for k in r.skewers(b)
    ] == case["skewers"]
    assert [
        {"first": n(x.first), "second": n(x.second), "color": c(x.color)} for x in r.batteries(b)
    ] == case["batteries"]
    assert [
        {"defender": n(d.defender), "target": n(d.target), "color": c(d.color)}
        for d in r.sole_defenders(b)
    ] == case["soleDefenders"]
    assert [
        {"square": n(o.square), "targets": [n(t) for t in o.targets], "color": c(o.color)}
        for o in r.overloaded(b)
    ] == case["overloaded"]
    if case["move"]:
        m = chess.Move.from_uci(case["move"])
        assert [
            {"slider": n(d.slider), "target": n(d.target), "color": c(d.color)}
            for d in r.discovered(b, m)
        ] == case["discovered"]
        assert [
            {
                "square": n(x.square),
                "slider": n(x.slider),
                "target": n(x.target),
                "color": c(x.color),
            }
            for x in r.blocks(b, m)
        ] == case["blocks"]
