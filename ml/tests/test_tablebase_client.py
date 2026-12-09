"""Tests for the Lichess tablebase client. A fake fetch stands in for the network."""

from pathlib import Path
from typing import Any

from premove_ml.tablebase import LichessTablebase, key

KPK = "8/8/8/8/8/4k3/4P3/4K3 w - - 0 1"


class Fake:
    def __init__(self, *answers: tuple[int, dict[str, Any] | None]) -> None:
        self.answers = list(answers)
        self.asked: list[str] = []

    def __call__(self, fen: str) -> tuple[int, dict[str, Any] | None]:
        self.asked.append(fen)
        return self.answers.pop(0)


def test_probe_caches_by_fen_without_move_number(tmp_path: Path) -> None:
    fetch = Fake((200, {"category": "cursed-win"}))
    path = tmp_path / "tb.json"
    table = LichessTablebase(path, fetch, wait=lambda _: None)
    assert table.probe(KPK) == "draw"
    assert table.probe(KPK.replace(" 1", " 40")) == "draw"
    assert fetch.asked == [KPK]
    assert LichessTablebase(path, Fake(), wait=lambda _: None).probe(KPK) == "draw"
    assert key(KPK) == "8/8/8/8/8/4k3/4P3/4K3 w - - 0"


def test_rate_limit_waits_a_minute_then_retries(tmp_path: Path) -> None:
    waits: list[float] = []
    fetch = Fake((429, None), (200, {"category": "win"}))
    table = LichessTablebase(tmp_path / "tb.json", fetch, wait=waits.append)
    assert table.probe(KPK) == "win"
    assert 60.0 in waits


def test_out_of_range_and_failures_make_no_answer(tmp_path: Path) -> None:
    fetch = Fake((500, None))
    table = LichessTablebase(tmp_path / "tb.json", fetch, wait=lambda _: None)
    assert table.probe("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1") is None
    assert table.probe(KPK) is None
    assert fetch.asked == [KPK]
    assert not (tmp_path / "tb.json").exists()
