import datetime
import email.message
import io
import json
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import chess
import duckdb
import pytest
import zstandard

from premove_ml import dump_extract
from premove_ml.dump_extract import (
    game_rows,
    header_check,
    iter_games,
    main,
    phase_of,
    player_key,
    run,
    speed_of,
)
from premove_ml.split import split_of

START_FEN = chess.STARTING_FEN
OPENING = ["e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5"]
MATE = ["f3", "e5", "g4", "Qh4#"]
V = f"positions-{dump_extract.POSITIONS_VERSION}"
"""Output folder name of the current positions version."""


def clk(seconds: int) -> str:
    return f"{seconds // 3600}:{seconds // 60 % 60:02d}:{seconds % 60:02d}"


def pgn(
    sans: list[str] = OPENING,
    *,
    tc: str = "600+0",
    elos: tuple[str, str] = ("1800", "1700"),
    names: tuple[str, str] = ("a", "b"),
    date: str = "2026.10.05",
    time: str = "13:05:09",
    title: str | None = None,
    site: str = "abcd1234",
    evals: list[str | None] | None = None,
    clocks: list[int | None] | None = None,
    result: str = "*",
) -> str:
    """One game in Lichess dump format. Evals and clocks default to one per move."""
    base = int(tc.split("+")[0]) if "+" in tc else 0
    evals = evals if evals is not None else [f"0.{i + 1}" for i in range(len(sans))]
    clocks = clocks if clocks is not None else [base - 2 * (i // 2) for i in range(len(sans))]
    tags = {
        "Event": "Rated Rapid game",
        "Site": f"https://lichess.org/{site}",
        "White": names[0],
        "Black": names[1],
        "UTCDate": date,
        "UTCTime": time,
        "Result": result,
        "WhiteElo": elos[0],
        "BlackElo": elos[1],
        "TimeControl": tc,
        "Termination": "Normal",
    }
    if title:
        tags["WhiteTitle"] = title
    head = "".join(f'[{k} "{v}"]\n' for k, v in tags.items())
    parts = []
    for i, san in enumerate(sans):
        number = f"{i // 2 + 1}." if i % 2 == 0 else f"{i // 2 + 1}..."
        notes = []
        if evals[i] is not None:
            notes.append(f"[%eval {evals[i]}]")
        if clocks[i] is not None:
            notes.append(f"[%clk {clk(clocks[i] or 0)}]")
        comment = f" {{ {' '.join(notes)} }}" if notes else ""
        parts.append(f"{number} {san}{comment}")
    return f"{head}\n{' '.join(parts)} {result}\n\n"


def dump_bytes(games: list[str]) -> bytes:
    return zstandard.ZstdCompressor().compress("".join(games).encode())


def write_dump(path: Path, games: list[str]) -> Path:
    path.write_bytes(dump_bytes(games))
    return path


# Header filter


@pytest.mark.parametrize(
    ("game", "reason"),
    [
        (pgn(tc="600+0"), "kept"),
        (pgn(tc="1800+0"), "kept"),
        (pgn(tc="180+2"), "speed"),
        (pgn(tc="479+0"), "speed"),
        (pgn(tc="-"), "speed"),
        (pgn(elos=("800", "1599")), "kept"),
        (pgn(elos=("799", "1800")), "rating"),
        (pgn(elos=("1800", "799")), "rating"),
        (pgn(elos=("1800", "?")), "rating"),
        (pgn(title="BOT"), "bot"),
        (pgn(evals=[None] * 6), "no_eval"),
        (pgn(clocks=[None] * 6), "no_clock"),
    ],
)
def test_header_check(game: str, reason: str) -> None:
    assert header_check(game.encode()) == reason


def test_speed_edges() -> None:
    assert speed_of("480+0") == ("rapid", 480, 0)
    assert speed_of("1500+0") == ("classical", 1500, 0)
    assert speed_of("300+5") == ("rapid", 300, 5)
    assert speed_of("1499+0") == ("rapid", 1499, 0)
    assert speed_of("479+0") is None
    assert speed_of("-") is None


# Rows of one game


def test_rows_of_a_six_ply_game() -> None:
    rows, reason, _ = game_rows(pgn())
    assert reason is None
    assert len(rows) == 6
    assert rows[0]["fen_before"] == START_FEN
    assert [r["uci"] for r in rows] == ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "f8c5"]
    assert [r["mover"] for r in rows] == ["w", "b"] * 3
    assert [r["ply"] for r in rows] == [1, 2, 3, 4, 5, 6]
    assert rows[0]["mover_elo"] == 1800 and rows[0]["opp_elo"] == 1700
    assert rows[1]["mover_elo"] == 1700 and rows[1]["opp_elo"] == 1800
    assert rows[0]["game_id"] == "abcd1234"
    assert rows[0]["split"] == split_of("abcd1234")
    assert rows[0]["speed"] == "rapid" and rows[0]["base_s"] == 600


def test_player_keys_match_across_colours_and_case() -> None:
    first, _, _ = game_rows(pgn(names=("Alice", "Bob")))
    second, _, _ = game_rows(pgn(names=("bob", "ALICE"), site="efgh5678"))
    alice, bob = player_key("Alice"), player_key("Bob")
    assert len(alice) == 16 and alice != bob
    assert (first[0]["mover_id"], first[0]["opp_id"]) == (alice, bob)
    assert (first[1]["mover_id"], first[1]["opp_id"]) == (bob, alice)
    assert (second[0]["mover_id"], second[1]["mover_id"]) == (bob, alice)


def test_rows_carry_the_game_start_in_utc() -> None:
    rows, _, _ = game_rows(pgn(date="2026.10.31", time="23:59:58"))
    start = datetime.datetime(2026, 10, 31, 23, 59, 58, tzinfo=datetime.UTC)
    assert {r["played_at"] for r in rows} == {start}


@pytest.mark.parametrize(("date", "time"), [("????.??.??", "13:05:09"), ("2026.10.05", "??:??:??")])
def test_a_bad_start_skips_the_game(date: str, time: str) -> None:
    assert game_rows(pgn(date=date, time=time))[1] == "bad_header"


def test_evals_shift_by_one_ply_and_mates_parse() -> None:
    evals: list[str | None] = ["0.2", "-1.5", "#-3", "#2", "0.0", "3.25"]
    rows, reason, _ = game_rows(pgn(evals=evals))
    assert reason is None
    assert rows[0]["eval_before_cp"] is None and rows[0]["eval_before_mate"] is None
    assert rows[0]["eval_after_cp"] == 20
    assert rows[1]["eval_before_cp"] == 20 and rows[1]["eval_after_cp"] == -150
    assert rows[2]["eval_after_cp"] is None and rows[2]["eval_after_mate"] == -3
    assert rows[3]["eval_before_mate"] == -3 and rows[3]["eval_after_mate"] == 2
    assert rows[5]["eval_after_cp"] == 325


def test_clocks_and_think_time_with_increment() -> None:
    # 600+5. Each side's first move gets no increment. White's third move gains time.
    clocks: list[int | None] = [600, 598, 590, 580, 600, 584]
    rows, reason, clamped = game_rows(pgn(tc="600+5", clocks=clocks))
    assert reason is None
    assert rows[0]["clock_before_s"] == 600 and rows[0]["think_s"] == 0
    assert rows[1]["clock_before_s"] == 600 and rows[1]["think_s"] == 2
    assert rows[1]["opp_clock_s"] == 600
    assert rows[2]["clock_before_s"] == 600 and rows[2]["think_s"] == 15
    assert rows[3]["think_s"] == 598 - 580 + 5
    assert rows[4]["think_s"] == 0  # 590 to 600 is a gain of 10, past the 5 s increment
    assert rows[5]["think_s"] == 580 - 584 + 5
    assert rows[5]["opp_clock_s"] == 600
    assert clamped == 1


@pytest.mark.parametrize(
    ("fen", "ply", "phase"),
    [
        ("r1bqkb1r/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBN1 w - - 0 1", 19, "opening"),  # 11 pieces
        ("r1bqkb1r/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBN1 w - - 0 1", 20, "middlegame"),
        ("r1bqkb2/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBN1 w - - 0 1", 5, "middlegame"),  # 10
        ("r1b1k3/pppppppp/8/8/8/8/PPPPPPPP/RNB1KB2 w - - 0 1", 40, "endgame"),  # 6
        ("4k3/8/8/8/8/8/8/4K3 w - - 0 1", 1, "endgame"),
    ],
)
def test_phase_rule_v1(fen: str, ply: int, phase: str) -> None:
    assert phase_of(chess.Board(fen), ply) == phase


def test_rows_carry_pieces_phase_result_and_termination() -> None:
    rows, _, _ = game_rows(pgn(result="1-0"))
    assert rows[0]["pieces"] == 14 and rows[0]["phase"] == "opening"
    assert rows[0]["result"] == "1-0" and rows[0]["termination"] == "Normal"


@pytest.mark.parametrize(
    ("game", "reason"),
    [
        (pgn(evals=["0.1", "0.2", None, "0.3", "0.4", "0.5"]), "missing_eval"),
        (pgn(clocks=[600, 600, None, 598, 597, 596]), "missing_clock"),
        (pgn(["e4", "e5", "Ke3"]), "illegal"),
        (pgn(evals=["0.1", "0.2", "0.3", "0.4", "0.5", None]), "missing_eval"),
    ],
)
def test_skips_count_by_reason(game: str, reason: str) -> None:
    rows, got, _ = game_rows(game)
    assert got == reason and rows == []


def test_last_move_of_a_mate_needs_no_eval() -> None:
    rows, reason, _ = game_rows(pgn(MATE, evals=["-0.5", "-0.4", "#-1", None], result="0-1"))
    assert reason is None and len(rows) == 4
    assert rows[3]["eval_after_cp"] is None and rows[3]["eval_after_mate"] is None


# Splitter


def test_splitter_joins_games_cut_across_chunks() -> None:
    games = [pgn(site=f"g{i}") for i in range(3)]
    text = "".join(games).encode()
    cut1 = text.index(b"[Event", 10) - 1  # inside the blank line before game 2
    cut2 = len(games[0]) + len(games[1]) // 2  # inside game 2's movetext
    out = list(iter_games([text[:cut1], text[cut1:cut2], text[cut2:]]))
    assert len(out) == 3
    assert [g.decode() for g in out] == [g.rstrip("\n") + "\n" for g in games]


# The job


@pytest.fixture
def fixture_games() -> list[str]:
    """Ten raw games. Every third is blitz and fails the header filter."""
    return [pgn(site=f"game{i:04d}", tc="180+0" if i % 3 == 0 else "600+0") for i in range(10)]


def counts(folder: Path) -> int:
    return int(
        duckdb.execute(
            f"SELECT count(*) FROM read_parquet('{folder.as_posix()}/shard-*.parquet')"
        ).fetchall()[0][0]
    )


def job(source: Path | str, out: Path, **kw: Any) -> int:
    args: dict[str, Any] = {"shard_games": 4, "workers": 1, "commit": "c0ffee", "mlruns_dir": None}
    return run("2026-10", out, source=str(source), **(args | kw))


def test_job_writes_shards_progress_and_manifest(tmp_path: Path, fixture_games: list[str]) -> None:
    src = write_dump(tmp_path / "d.pgn.zst", fixture_games)
    assert job(src, tmp_path / "out") == 0
    folder = tmp_path / "out" / V / "2026-10"
    assert sorted(p.name for p in folder.glob("shard-*.parquet")) == [
        "shard-0000.parquet",
        "shard-0001.parquet",
        "shard-0002.parquet",
    ]
    manifest = json.loads((folder / "manifest.json").read_text("utf-8"))
    assert manifest["games_raw"] == 10
    assert manifest["header"] == {"kept": 6, "speed": 4}
    assert manifest["games_kept"] == 6
    assert sum(manifest["rows"].values()) == 36 == counts(folder)
    assert manifest["no_eval"] == 0
    assert manifest["input"]["bytes"] == src.stat().st_size
    progress = (folder / "progress.json").read_text("utf-8")
    assert "fen" not in progress.lower() and "game0" not in progress
    assert json.loads(progress)["stopped_early"] is False


def test_no_eval_games_are_counted(tmp_path: Path) -> None:
    games = [pgn(site="a"), pgn(site="b", evals=[None] * 6), pgn(site="c", tc="60+0")]
    src = write_dump(tmp_path / "d.pgn.zst", games)
    assert job(src, tmp_path / "out") == 0
    folder = tmp_path / "out" / V / "2026-10"
    manifest = json.loads((folder / "manifest.json").read_text("utf-8"))
    progress = json.loads((folder / "progress.json").read_text("utf-8"))
    assert manifest["no_eval"] == 1 == progress["no_eval"]


def test_limit_games_caps_raw_games(tmp_path: Path, fixture_games: list[str]) -> None:
    src = write_dump(tmp_path / "d.pgn.zst", fixture_games)
    assert job(src, tmp_path / "out", limit_games=5) == 0
    folder = tmp_path / "out" / V / "2026-10-sample"
    manifest = json.loads((folder / "manifest.json").read_text("utf-8"))
    assert manifest["games_raw"] == 5 and manifest["limit_games"] == 5


def test_stop_early_then_resume_skips_done_shards(
    tmp_path: Path, fixture_games: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    src = write_dump(tmp_path / "d.pgn.zst", fixture_games)
    folder = tmp_path / "out" / V / "2026-10"
    assert job(src, tmp_path / "out", stop_after_s=0) == 0
    progress = json.loads((folder / "progress.json").read_text("utf-8"))
    assert progress["stopped_early"] is True and progress["shards_done"] == 0
    assert not (folder / "manifest.json").exists()

    # Stop after the first shard: the clock jumps past the budget once shard 0 exists.
    first = folder / "shard-0000.parquet"
    monkeypatch.setattr(dump_extract, "_now", lambda: 100.0 if first.exists() else 0.0)
    assert job(src, tmp_path / "out", stop_after_s=50) == 0
    progress = json.loads((folder / "progress.json").read_text("utf-8"))
    assert progress["stopped_early"] is True and progress["shards_done"] == 1
    monkeypatch.undo()

    parsed: list[str] = []
    real = dump_extract.game_rows

    def spy(text: str) -> Any:
        parsed.append(text)
        return real(text)

    monkeypatch.setattr(dump_extract, "game_rows", spy)
    done_before = progress["shards_done"]
    assert job(src, tmp_path / "out") == 0
    assert (folder / "manifest.json").exists()
    assert json.loads((folder / "progress.json").read_text("utf-8"))["stopped_early"] is False
    kept_in_done = sum(1 for i in range(done_before * 4) if i % 3)
    assert len(parsed) == 6 - kept_in_done
    assert counts(folder) == 36


def test_sha256_mismatch_stops_without_manifest(tmp_path: Path, fixture_games: list[str]) -> None:
    src = write_dump(tmp_path / "d.pgn.zst", fixture_games)
    assert job(src, tmp_path / "out", expect_sha256="0" * 64) == 1
    assert not (tmp_path / "out" / V / "2026-10" / "manifest.json").exists()


def test_lock_refuses_a_second_run(tmp_path: Path, fixture_games: list[str]) -> None:
    src = write_dump(tmp_path / "d.pgn.zst", fixture_games)
    folder = tmp_path / "out" / V / "2026-10"
    folder.mkdir(parents=True)
    (folder / "job.lock").write_text(str(os.getpid()), "utf-8")
    assert job(src, tmp_path / "out") == 1


# HTTP source


class FakeResponse(io.BytesIO):
    def __init__(
        self, data: bytes, headers: dict[str, str], fail_at: int | None, close_at: int | None = None
    ) -> None:
        super().__init__(data)
        self.headers = email.message.Message()
        for k, v in headers.items():
            self.headers[k] = v
        self.status = 206 if "Content-Range" in headers else 200
        self.fail_at = fail_at
        self.close_at = close_at

    def read(self, n: int | None = -1) -> bytes:
        if self.close_at is not None and self.tell() >= self.close_at:
            return b""  # a clean early close, like http.client after the server hangs up
        if self.close_at is not None and n is not None and n > 0:
            n = min(n, self.close_at - self.tell())
        if self.fail_at is not None and self.tell() >= self.fail_at:
            raise ConnectionResetError("dropped")
        if self.fail_at is not None and n is not None and n > 0:
            n = min(n, self.fail_at - self.tell())
        return super().read(n)


class FakeServer:
    """Serves one dump over fake HTTP. Drops the first connection after `fail_at` bytes."""

    def __init__(self, data: bytes, modified: str = "Sat, 01 Nov 2026 00:00:00 GMT") -> None:
        self.data, self.modified = data, modified
        self.fail_at: int | None = None
        self.close_at: int | None = None
        self.close_every_time = False
        self.ranges: list[str | None] = []

    def __call__(self, request: Any, timeout: float = 0) -> FakeResponse:
        rng = request.get_header("Range")
        self.ranges.append(rng)
        start = int(rng.split("=")[1].rstrip("-")) if rng else 0
        headers = {"Content-Length": str(len(self.data) - start), "Last-Modified": self.modified}
        if rng:
            headers["Content-Range"] = f"bytes {start}-{len(self.data) - 1}/{len(self.data)}"
        fail, self.fail_at = self.fail_at, None
        close = self.close_at
        if not self.close_every_time:
            self.close_at = None
        return FakeResponse(
            self.data[start:], headers, fail, None if close is None else close - start
        )


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch, fixture_games: list[str]) -> Iterator[FakeServer]:
    fake = FakeServer(dump_bytes(fixture_games))
    monkeypatch.setattr(dump_extract, "_urlopen", fake)
    monkeypatch.setattr(dump_extract, "_sleep", lambda _: None)
    yield fake


URL = "https://example.test/d.pgn.zst"


def test_range_resume_gives_the_same_output(tmp_path: Path, server: FakeServer) -> None:
    assert job(URL, tmp_path / "clean", expect_sha256=None) == 0
    server.fail_at = len(server.data) // 2
    assert job(URL, tmp_path / "dropped") == 0
    assert server.ranges[-1] == f"bytes={len(server.data) // 2}-"
    a = json.loads((tmp_path / "clean" / V / "2026-10/manifest.json").read_text("utf-8"))
    b = json.loads((tmp_path / "dropped" / V / "2026-10/manifest.json").read_text("utf-8"))
    assert a["rows"] == b["rows"] and a["input"]["sha256"] == b["input"]["sha256"]
    assert b["input"]["last_modified"] == server.modified


def test_resume_refuses_another_file(tmp_path: Path, server: FakeServer) -> None:
    assert job(URL, tmp_path / "out", stop_after_s=0) == 0
    server.modified = "Sun, 02 Nov 2026 00:00:00 GMT"
    assert job(URL, tmp_path / "out") == 1


def test_cli_rejects_zero_workers(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--month", "2026-10", "--workers", "0"]) == 1
    assert "--workers" in capsys.readouterr().err


def test_shard_rows_have_the_schema(tmp_path: Path, fixture_games: list[str]) -> None:
    src = write_dump(tmp_path / "d.pgn.zst", fixture_games)
    assert job(src, tmp_path / "out") == 0
    folder = tmp_path / "out" / V / "2026-10"
    cols = [
        r[0]
        for r in duckdb.execute(
            f"DESCRIBE SELECT * FROM '{folder.as_posix()}/shard-0000.parquet'"
        ).fetchall()
    ]
    assert cols == list(dump_extract.SCHEMA.names)
    assert {"mover_id", "opp_id", "played_at"} <= set(cols)


def test_two_workers_give_the_same_rows_as_one(tmp_path: Path, fixture_games: list[str]) -> None:
    src = write_dump(tmp_path / "d.pgn.zst", fixture_games)
    assert job(src, tmp_path / "one") == 0
    assert job(src, tmp_path / "two", workers=2, shard_games=2) == 0
    a = json.loads((tmp_path / "one" / V / "2026-10/manifest.json").read_text("utf-8"))
    b = json.loads((tmp_path / "two" / V / "2026-10/manifest.json").read_text("utf-8"))
    assert a["rows"] == b["rows"] and b["shards"] == 5


def test_import_does_not_load_mlflow() -> None:
    # The Kaggle kernel installs the wheel without mlflow.
    code = "import sys, premove_ml.dump_extract; sys.exit('mlflow' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


def test_a_clean_early_close_resumes_with_range(tmp_path: Path, server: FakeServer) -> None:
    assert job(URL, tmp_path / "clean") == 0
    server.close_at = len(server.data) // 3
    assert job(URL, tmp_path / "closed") == 0
    assert server.ranges[-1] == f"bytes={len(server.data) // 3}-"
    a = json.loads((tmp_path / "clean" / V / "2026-10/manifest.json").read_text("utf-8"))
    b = json.loads((tmp_path / "closed" / V / "2026-10/manifest.json").read_text("utf-8"))
    assert a["rows"] == b["rows"] and a["games_raw"] == b["games_raw"] == 10


def test_a_stream_that_keeps_closing_fails_without_manifest(
    tmp_path: Path, server: FakeServer, capsys: pytest.CaptureFixture[str]
) -> None:
    server.close_at, server.close_every_time = len(server.data) // 3, True
    assert job(URL, tmp_path / "out") == 1
    assert "failed at byte" in capsys.readouterr().err
    assert not (tmp_path / "out" / V / "2026-10/manifest.json").exists()
