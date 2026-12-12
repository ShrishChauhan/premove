"""Tests for the Lichess cloud eval oracle. A fake fetch stands in for the network."""

import json
from pathlib import Path
from typing import Any

import chess
import pytest

from premove_chess import Cp, Mate
from premove_chess.coach_facts import Analysis
from premove_ml.cloud_eval import CloudEvalOracle, ply_bucket

START = chess.STARTING_FEN
LATE = "4k3/8/8/8/8/8/4P3/4K3 w - - 0 31"


class Engine:
    def __init__(self) -> None:
        self.asked: list[str] = []

    def analyse(self, fen: str) -> Analysis:
        self.asked.append(fen)
        return Cp(7), ["e2e3"]


class Fetch:
    def __init__(self, *answers: tuple[int, dict[str, Any] | None]) -> None:
        self.answers = list(answers)
        self.calls = 0

    def __call__(self, fen: str) -> tuple[int, dict[str, Any] | None]:
        self.calls += 1
        return self.answers.pop(0)


def deep(cp: int | None = None, mate: int | None = None, depth: int = 30) -> dict[str, Any]:
    pv: dict[str, Any] = {"moves": "e2e4 e7e5"}
    pv |= {"cp": cp} if cp is not None else {"mate": mate}
    return {"depth": depth, "pvs": [pv]}


def oracle(tmp_path: Path, fetch: Fetch, engine: Engine | None = None) -> CloudEvalOracle:
    return CloudEvalOracle(
        engine or Engine(), tmp_path / "cloud.json", fetch=fetch, wait=lambda s: None
    )


def test_deep_answer_is_used(tmp_path: Path) -> None:
    engine = Engine()
    o = oracle(tmp_path, Fetch((200, deep(cp=31))), engine)
    assert o.analyse(START) == (Cp(31), ["e2e4", "e7e5"])
    assert engine.asked == []


def test_mate_is_read_from_whites_view(tmp_path: Path) -> None:
    o = oracle(tmp_path, Fetch((200, deep(mate=-3))))
    assert o.analyse(START)[0] == Mate(-3)


def test_shallow_or_missing_falls_back_to_the_engine(tmp_path: Path) -> None:
    engine = Engine()
    o = oracle(tmp_path, Fetch((200, deep(cp=31, depth=12)), (404, None)), engine)
    assert o.analyse(START) == (Cp(7), ["e2e3"])
    assert o.analyse(LATE) == (Cp(7), ["e2e3"])
    assert len(engine.asked) == 2


def test_rate_limit_waits_and_retries_once(tmp_path: Path) -> None:
    waits: list[float] = []
    fetch = Fetch((429, None), (200, deep(cp=5)))
    o = CloudEvalOracle(Engine(), tmp_path / "c.json", fetch=fetch, wait=waits.append)
    assert o.analyse(START)[0] == Cp(5)
    assert 60 in waits
    assert fetch.calls == 2


def test_cache_by_epd_survives_a_new_oracle(tmp_path: Path) -> None:
    fetch = Fetch((200, deep(cp=31)), (404, None))
    o = oracle(tmp_path, fetch)
    o.analyse(START)
    o.analyse(START.replace(" 0 1", " 4 9"))
    o.analyse(LATE)
    assert fetch.calls == 2
    again = oracle(tmp_path, Fetch())
    assert again.analyse(START)[0] == Cp(31)
    assert json.loads((tmp_path / "cloud.json").read_text("utf-8"))


def test_hit_rate_by_ply_bucket(tmp_path: Path) -> None:
    o = oracle(tmp_path, Fetch((200, deep(cp=31)), (404, None)))
    o.analyse(START)
    o.analyse(LATE)
    o.analyse(START)
    assert ply_bucket(START) == "0-19"
    assert ply_bucket(LATE) == "60+"
    assert o.hit_rates() == {
        "0-19": {"positions": 1, "hits": 1},
        "60+": {"positions": 1, "hits": 0},
    }


def test_castling_as_king_takes_rook_becomes_the_king_move(tmp_path: Path) -> None:
    fen = "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1"
    body = {"depth": 30, "pvs": [{"cp": 0, "moves": "e1h1 e8a8 zz"}]}
    o = oracle(tmp_path, Fetch((200, body)))
    assert o.analyse(fen)[1] == ["e1g1", "e8c8"]


def test_forbid_probes_go_to_the_fallback(tmp_path: Path) -> None:
    class Forbids(Engine):
        def analyse_without(self, fen: str, uci: str) -> tuple[Cp, list[str]]:
            return Cp(42), ["d2d4"]

    assert oracle(tmp_path, Fetch(), Forbids()).analyse_without(START, "e2e4") == (
        Cp(42),
        ["d2d4"],
    )
    with pytest.raises(KeyError):
        oracle(tmp_path, Fetch()).analyse_without(START, "e2e4")


def test_network_error_falls_back_without_caching(tmp_path: Path) -> None:
    def broken(fen: str) -> tuple[int, dict[str, Any] | None]:
        raise OSError("certificate verify failed")

    o = CloudEvalOracle(Engine(), tmp_path / "c.json", fetch=broken, wait=lambda s: None)
    assert o.analyse(START) == Engine().analyse(START)
    assert not (tmp_path / "c.json").exists()
