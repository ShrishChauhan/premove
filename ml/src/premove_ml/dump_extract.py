r"""Stream one Lichess monthly dump and write Parquet shards of positions with clock and eval.

Run from the repo root. Try a slice first:

    uv run --package premove-ml python -m premove_ml.dump_extract --month 2026-10 \\
        --limit-games 200000 --shard-games 50000 --workers 2

The dump is never stored. The reader downloads and decompresses it in chunks, splits it into
games and checks only the header lines. Kept games of one shard go to a worker, which parses
them with python-chess and writes one Parquet file. Shard k holds raw games k*G to (k+1)*G-1 of
the file, so a rerun of the same file skips finished shards. `progress.json` holds counts and
times only, never a game. `manifest.json` follows when the whole file (or the limit) is read.
"""

import argparse
import hashlib
import http.client
import io
import multiprocessing
import os
import sys
import time
import urllib.request
from collections import Counter, deque
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from multiprocessing.pool import AsyncResult
from pathlib import Path
from typing import IO, Any, cast

import chess
import chess.pgn
import pyarrow as pa
import pyarrow.parquet as pq
import zstandard

from premove_ml import USER_AGENT
from premove_ml.paths import DATA_DIR, MLRUNS_DIR
from premove_ml.split import SPLIT_RULE_VERSION, split_of
from premove_ml.theme_features import _code_state, _read_json, _take_lock, _write_json

POSITIONS_VERSION = "v2"
"""v2 adds player keys and the game start time, and lowers the rating floor from 1600 to 800."""
DUMP_URL = "https://database.lichess.org/standard/lichess_db_standard_rated_{month}.pgn.zst"
SHA256_URL = "https://database.lichess.org/standard/sha256sums.txt"

SHARD_RULE = "v1: shard k holds raw games k*G to (k+1)*G-1 of the dump, in file order"
PHASE_RULE = (
    "v1: endgame when 6 or fewer non-pawn, non-king pieces. Middlegame from ply 20 or with"
    " 10 or fewer such pieces. Else opening. Our approximation: dumps have no Lichess division."
)
FILTERS = (
    "rapid or classical (base + 40 x increment >= 480 s), both ratings >= 800, no BOT,"
    " %clk and %eval on every move (the last move of a mate or stalemate may lack %eval)"
)

MIN_ELO = 800
SHARD_GAMES = 1_000_000
CHUNK_BYTES = 16 << 20
ROW_GROUP = 50_000
"""Rows per Parquet row group. A worker holds at most one group in memory."""

RETRIES = 5

SCHEMA = pa.schema(
    [
        ("game_id", pa.string()),
        ("split", pa.string()),
        ("ply", pa.int32()),
        ("speed", pa.string()),
        ("base_s", pa.int32()),
        ("inc_s", pa.int32()),
        ("fen_before", pa.string()),
        ("uci", pa.string()),
        ("mover", pa.string()),
        ("mover_elo", pa.int32()),
        ("opp_elo", pa.int32()),
        ("clock_before_s", pa.float32()),
        ("clock_after_s", pa.float32()),
        ("opp_clock_s", pa.float32()),
        ("think_s", pa.float32()),
        ("eval_before_cp", pa.int32()),
        ("eval_before_mate", pa.int32()),
        ("eval_after_cp", pa.int32()),
        ("eval_after_mate", pa.int32()),
        ("pieces", pa.int32()),
        ("phase", pa.string()),
        ("result", pa.string()),
        ("termination", pa.string()),
        ("mover_id", pa.string()),
        ("opp_id", pa.string()),
        ("played_at", pa.timestamp("s", tz="UTC")),
    ]
)
"""One row per ply: the position before the move. Evals are from White's view."""

_urlopen = urllib.request.urlopen
_sleep = time.sleep
_now = time.perf_counter
"""Tests replace these three, so no test touches the network or waits."""


class DumpError(Exception):
    """The download failed or changed under us. The message never holds a game."""


def player_key(username: str) -> str:
    """Join key for one player: the first 16 hex characters of md5 of the lowercased name.

    Lichess names ignore case. The dump is public, so this is a key, not anonymisation. It keeps
    names out of our tables. 64 bits make a collision among a month's players very unlikely.
    """
    return hashlib.md5(username.lower().encode()).hexdigest()[:16]


# Header pass: bytes only, no PGN parsing.


def speed_of(time_control: str) -> tuple[str, int, int] | None:
    """Return (speed, base, increment) for rapid and classical. None for other speeds.

    Lichess estimates a game's length as base + 40 x increment seconds. Rapid is 480 to 1499 s,
    classical 1500 s or more.
    """
    base, plus, inc = time_control.partition("+")
    if not plus or not base.isdigit() or not inc.isdigit():
        return None
    estimate = int(base) + 40 * int(inc)
    if estimate >= 1500:
        return "classical", int(base), int(inc)
    return ("rapid", int(base), int(inc)) if estimate >= 480 else None


def _tag(head: bytes, name: bytes) -> bytes | None:
    start = head.find(b"[" + name + b' "')
    if start < 0:
        return None
    start += len(name) + 3
    return head[start : head.find(b'"]', start)]


def header_check(game: bytes) -> str:
    """Return "kept", or the first header filter the game fails.

    Reasons in order: speed, rating, bot, no_eval, no_clock. "no_eval" counts games that pass
    speed, rating and BOT but nobody had analysed. It measures the selection bias.
    """
    split = game.find(b"\n\n")
    head, moves = (game, b"") if split < 0 else (game[:split], game[split:])
    tc = _tag(head, b"TimeControl")
    if tc is None or speed_of(tc.decode()) is None:
        return "speed"
    for name in (b"WhiteElo", b"BlackElo"):
        elo = _tag(head, name)
        if elo is None or not elo.isdigit() or int(elo) < MIN_ELO:
            return "rating"
    if _tag(head, b"WhiteTitle") == b"BOT" or _tag(head, b"BlackTitle") == b"BOT":
        return "bot"
    if b"%eval" not in moves:
        return "no_eval"
    return "kept" if b"%clk" in moves else "no_clock"


def iter_games(chunks: Iterable[bytes]) -> Iterator[bytes]:
    """Split decompressed dump bytes into games. Each game ends with one newline.

    A game starts at each `[Event ` that follows a blank line. A game cut by a chunk edge
    waits for the next chunk.
    """
    buf = b""
    for chunk in chunks:
        buf += chunk
        start = 0
        while (cut := buf.find(b"\n\n[Event ", start)) >= 0:
            yield buf[start : cut + 1]
            start = cut + 2
        buf = buf[start:]
    if buf.strip():
        yield buf.rstrip(b"\n") + b"\n"


# Move pass: python-chess, in the workers.


def phase_of(board: chess.Board, ply: int) -> str:
    """Return the phase under phase rule v1 for the position before move `ply` (1 based)."""
    pieces = chess.popcount(board.occupied & ~board.pawns & ~board.kings)
    if pieces <= 6:
        return "endgame"
    return "middlegame" if ply >= 20 or pieces <= 10 else "opening"


def _score(node: chess.pgn.ChildNode) -> tuple[int | None, int | None]:
    pov = node.eval()
    if pov is None:
        return None, None
    white = pov.white()
    return white.score(), white.mate()


def game_rows(text: str) -> tuple[list[dict[str, Any]], str | None, int]:
    """Parse one kept game into rows, one per ply.

    Returns:
        (rows, skip reason or None, think times clamped to 0). Rows are empty when skipped.
    """
    game = chess.pgn.read_game(io.StringIO(text))
    if game is None or game.errors:
        return [], "illegal", 0
    h = game.headers
    if "FEN" in h:
        return [], "from_position", 0
    timing = speed_of(h.get("TimeControl", ""))
    elos = (h.get("WhiteElo", ""), h.get("BlackElo", ""))
    try:
        start = f"{h.get('UTCDate', '')} {h.get('UTCTime', '')}"
        played_at = datetime.strptime(start, "%Y.%m.%d %H:%M:%S").replace(tzinfo=UTC)
    except ValueError:
        played_at = None
    if timing is None or not all(e.isdigit() for e in elos) or played_at is None:
        return [], "bad_header", 0
    speed, base, inc = timing
    elo = {chess.WHITE: int(elos[0]), chess.BLACK: int(elos[1])}
    key = {chess.WHITE: player_key(h.get("White", "")), chess.BLACK: player_key(h.get("Black", ""))}
    nodes = list(game.mainline())
    if not nodes:
        return [], "no_moves", 0
    game_id = h.get("Site", "").rsplit("/", 1)[-1]
    split = split_of(game_id)
    board = game.board()
    last_clock: dict[bool, float | None] = {chess.WHITE: None, chess.BLACK: None}
    before: tuple[int | None, int | None] = (None, None)
    rows: list[dict[str, Any]] = []
    clamped = 0
    for ply, node in enumerate(nodes, start=1):
        clock = node.clock()
        if clock is None:
            return [], "missing_clock", 0
        mover = board.turn
        fen, phase = board.fen(), phase_of(board, ply)
        pieces = chess.popcount(board.occupied & ~board.pawns & ~board.kings)
        board.push(node.move)
        after = _score(node)
        if after == (None, None) and not (
            ply == len(nodes) and (board.is_checkmate() or board.is_stalemate())
        ):
            return [], "missing_eval", 0
        own = last_clock[mover]
        clock_before = float(base) if own is None else own
        # Lichess adds no increment to each side's first move.
        think = clock_before - clock + (0 if own is None else inc)
        if think < 0:
            clamped, think = clamped + 1, 0.0
        opp = last_clock[not mover]
        rows.append(
            {
                "game_id": game_id,
                "split": split,
                "ply": ply,
                "speed": speed,
                "base_s": base,
                "inc_s": inc,
                "fen_before": fen,
                "uci": node.move.uci(),
                "mover": "w" if mover == chess.WHITE else "b",
                "mover_elo": elo[mover],
                "opp_elo": elo[not mover],
                "clock_before_s": clock_before,
                "clock_after_s": clock,
                "opp_clock_s": float(base) if opp is None else opp,
                "think_s": think,
                "eval_before_cp": before[0],
                "eval_before_mate": before[1],
                "eval_after_cp": after[0],
                "eval_after_mate": after[1],
                "pieces": pieces,
                "phase": phase,
                "result": h.get("Result", ""),
                "termination": h.get("Termination", ""),
                "mover_id": key[mover],
                "opp_id": key[not mover],
                "played_at": played_at,
            }
        )
        last_clock[mover] = clock
        before = after
    return rows, None, clamped


@dataclass(frozen=True)
class _Shard:
    """One unit of work: the kept games of one raw-game range. Pickles to a worker."""

    index: int
    folder: str
    games: tuple[str, ...]

    @property
    def path(self) -> Path:
        return Path(self.folder) / f"shard-{self.index:04d}.parquet"


def _parse_shard(shard: _Shard) -> dict[str, Any]:
    """Write one shard to a `.part` file, then rename it. Returns counts, never rows."""
    started = time.perf_counter()
    part = shard.path.with_name(shard.path.name + ".part")
    skipped: Counter[str] = Counter()
    rows_by_split: Counter[str] = Counter()
    clamped = 0
    buffer: list[dict[str, Any]] = []
    with pq.ParquetWriter(part, SCHEMA) as writer:
        for text in shard.games:
            rows, reason, n = game_rows(text)
            if reason:
                skipped[reason] += 1
                continue
            clamped += n
            rows_by_split[rows[0]["split"]] += len(rows)
            buffer.extend(rows)
            if len(buffer) >= ROW_GROUP:
                writer.write_table(pa.Table.from_pylist(buffer, schema=SCHEMA))
                buffer = []
        if buffer:
            writer.write_table(pa.Table.from_pylist(buffer, schema=SCHEMA))
    os.replace(part, shard.path)
    return {
        "index": shard.index,
        "games_parsed": len(shard.games) - sum(skipped.values()),
        "rows": dict(rows_by_split),
        "skipped": dict(skipped),
        "clamped": clamped,
        "seconds": round(time.perf_counter() - started, 1),
    }


# Source: HTTP with Range resume, or a local file. Hashes the compressed bytes.


class _Source:
    """A readable compressed dump. Reopens a dropped HTTP stream at the byte it reached."""

    def __init__(self, source: str) -> None:
        self.source, self.pos = source, 0
        self.sha = hashlib.sha256()
        self.http = source.startswith(("http://", "https://"))
        if self.http:
            self._resp: Any = self._open(0)
            self.length = int(self._resp.headers.get("Content-Length") or 0)
            self.last_modified: str | None = self._resp.headers.get("Last-Modified")
        else:
            self._resp = Path(source).open("rb")  # noqa: SIM115 - close() closes it
            self.length = Path(source).stat().st_size
            self.last_modified = None

    def _open(self, pos: int) -> Any:
        headers = {"User-Agent": USER_AGENT} | ({"Range": f"bytes={pos}-"} if pos else {})
        return _urlopen(urllib.request.Request(self.source, headers=headers), timeout=60)

    def read(self, n: int = -1) -> bytes:
        for attempt in range(RETRIES + 1):
            try:
                data: bytes = self._resp.read(n)
                # http.client returns b"" when the server closes early. Below Content-Length
                # that is a dropped connection, not the end of the dump.
                if self.http and not data and n and self.pos < self.length:
                    raise ConnectionResetError("the server closed the stream early")
                break
            except (OSError, http.client.HTTPException) as err:
                if not self.http:
                    raise
                if attempt == RETRIES:
                    msg = f"the download failed at byte {self.pos:,} after {RETRIES} retries."
                    raise DumpError(msg) from err
                _sleep(2**attempt)
                self._resp.close()
                self._resp = self._open(self.pos)
                if self._resp.status != 206 or (
                    self._resp.headers.get("Last-Modified") != self.last_modified
                ):
                    raise DumpError("the server did not resume the same file. Rerun the job.")
        self.pos += len(data)
        self.sha.update(data)
        return data

    def close(self) -> None:
        self._resp.close()


def _chunks(source: _Source) -> Iterator[bytes]:
    reader = zstandard.ZstdDecompressor(max_window_size=2**31).stream_reader(
        cast(IO[bytes], source), read_size=1 << 20, read_across_frames=True
    )
    while chunk := reader.read(CHUNK_BYTES):
        yield chunk


def lichess_sha256(url: str) -> str | None:
    """Return the published sha256 of a dump from Lichess `sha256sums.txt`, or None."""
    name = url.rsplit("/", 1)[-1]
    request = urllib.request.Request(SHA256_URL, headers={"User-Agent": USER_AGENT})
    with _urlopen(request, timeout=60) as resp:
        for line in resp.read().decode().splitlines():
            digest, _, file = line.partition(" ")
            if file.strip().lstrip("*") == name:
                return str(digest)
    return None


# The job


def log_manifest(manifest: Mapping[str, Any], mlruns_dir: Path) -> None:
    """Log one MLflow run in the `dump-extract` experiment from a finished manifest."""
    import mlflow

    from premove_ml.tracking import start_run

    with start_run("dump-extract", mlruns_dir):
        mlflow.log_params(
            {
                "month": manifest["month"],
                "positions_version": manifest["positions_version"],
                "shard_games": manifest["shard_games"],
                "limit_games": manifest["limit_games"],
                "data_sha256": manifest["input"]["sha256"],
                "git_commits": " ".join(manifest["git_commits"]),
            }
        )
        metrics = {
            "games_raw": manifest["games_raw"],
            "games_kept": manifest["games_kept"],
            "no_eval": manifest["no_eval"],
            "rows": sum(manifest["rows"].values()),
            "wall_s": manifest["wall_s"],
        }
        metrics |= {f"rows_{split}": n for split, n in manifest["rows"].items()}
        mlflow.log_metrics(metrics)


def early_stop_note(progress: Mapping[str, Any]) -> str | None:
    """Return "stopped early, N of about M shards" when a progress file shows an early stop."""
    if not progress.get("stopped_early"):
        return None
    done, total = progress.get("shards_done", 0), progress.get("shards_estimate")
    return f"stopped early, {done} of about {total or '?'} shards"


def _sum(done: Mapping[str, Mapping[str, Any]], field: str) -> dict[str, int]:
    total: Counter[str] = Counter()
    for entry in done.values():
        total.update(entry[field])
    return dict(sorted(total.items()))


def run(
    month: str,
    out_dir: Path,
    *,
    source: str | None = None,
    shard_games: int = SHARD_GAMES,
    workers: int = 2,
    limit_games: int | None = None,
    stop_after_s: float | None = None,
    commit: str | None = None,
    expect_sha256: str | None = None,
    allow_commit_change: bool = False,
    mlruns_dir: Path | None = MLRUNS_DIR,
) -> int:
    """Extract positions from every shard of one dump that does not exist yet.

    Args:
        month: Dump month, for example "2026-10". Names the output folder.
        out_dir: Parent folder. Shards go to `positions-v1/<month>/`, or `<month>-sample/`
            with a limit.
        source: Dump URL or local `.pgn.zst` path. None means the Lichess URL of `month`.
        shard_games: Raw games per shard (shard rule v1). Fixed for the life of a folder.
        workers: Parser processes. 1 parses in this process.
        limit_games: Read only the first N raw games.
        stop_after_s: Start no new shard after this many seconds. Exit 0 without a manifest.
        commit: The code commit. None reads git and checks `ml/src` for uncommitted changes.
        expect_sha256: Required sha256 of the whole file. None uses the Lichess list for the
            default URL, and no check for other sources.
        allow_commit_change: Resume shards made by another commit or uncommitted code.
        mlruns_dir: MLflow store for the final run. None skips MLflow.

    Returns:
        0 on success or a clean early stop. 1 when a check fails. The message goes to stderr.
    """
    url = source or DUMP_URL.format(month=month)
    folder = (
        out_dir / f"positions-{POSITIONS_VERSION}" / (month + ("-sample" if limit_games else ""))
    )
    folder.mkdir(parents=True, exist_ok=True)
    lock = folder / "job.lock"
    if not _take_lock(lock):
        return 1
    dirty = False
    if commit is None:
        commit, dirty = _code_state()
    if expect_sha256 is None and source is None and limit_games is None:
        expect_sha256 = lichess_sha256(url)
    try:
        return _run_locked(
            month, url, folder, shard_games, workers, limit_games, stop_after_s, commit, dirty,
            expect_sha256, allow_commit_change, mlruns_dir,
        )  # fmt: skip
    except DumpError as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
    finally:
        lock.unlink(missing_ok=True)


def _run_locked(
    month: str,
    url: str,
    folder: Path,
    shard_games: int,
    workers: int,
    limit_games: int | None,
    stop_after_s: float | None,
    commit: str,
    dirty: bool,
    expect_sha256: str | None,
    allow_commit_change: bool,
    mlruns_dir: Path | None,
) -> int:
    progress_path = folder / "progress.json"
    old = _read_json(progress_path)
    for part in folder.glob("*.part"):
        part.unlink()
    stream = _Source(url)
    same = {
        "positions_version": POSITIONS_VERSION,
        "shard_games": shard_games,
        "limit_games": limit_games,
        "source_bytes": stream.length,
        "source_last_modified": stream.last_modified,
    }
    changed = [k for k, v in same.items() if old and old.get(k) != v]
    if changed:
        stream.close()
        print(
            f"error: {progress_path} comes from another file or settings ({', '.join(changed)})."
            " Shards follow the file's game order, so use a new output folder.",
            file=sys.stderr,
        )
        return 1
    done: dict[str, dict[str, Any]] = {}
    for key, entry in old.get("shards", {}).items():
        if (folder / f"shard-{key}.parquet").exists():
            done[key] = entry
    for path in folder.glob("shard-*.parquet"):
        if path.stem.removeprefix("shard-") not in done:
            path.unlink()  # A file without counts cannot enter the manifest. Redo it.
    seen = {entry["commit"] for entry in done.values()}
    if done and (seen != {commit} or dirty) and not allow_commit_change:
        stream.close()
        print(
            f"error: finished shards come from commit {', '.join(sorted(seen))}. This code is"
            f" {commit}{' with uncommitted ml/src changes' if dirty else ''}. Resume from the"
            " same commit, or pass --allow-commit-change.",
            file=sys.stderr,
        )
        return 1

    started = _now()
    wall_before = float(old.get("wall_s", 0)) if done else 0.0
    first = datetime.now(UTC).isoformat(timespec="seconds")
    state: dict[str, Any] = {"games_raw": 0, "stopped_early": False}

    def write_progress() -> dict[str, Any]:
        elapsed = max(_now() - started, 0.0)
        if limit_games:
            share = state["games_raw"] / limit_games
        else:
            share = stream.pos / stream.length if stream.length else 0.0
        reached = state["games_raw"] / shard_games
        progress = same | {
            "month": month,
            "workers": workers,
            "git_commit": commit,
            "dirty": dirty,
            "started": old.get("started", first) if done else first,
            "updated": datetime.now(UTC).isoformat(timespec="seconds"),
            "stopped_early": state["stopped_early"],
            "bytes_read": stream.pos,
            "share_read": round(share, 4),
            "shards_done": len(done),
            "shards_estimate": round(reached / share) if share else None,
            "games_raw": state["games_raw"],
            "header": _sum(done, "header"),
            "no_eval": sum(e["header"].get("no_eval", 0) for e in done.values()),
            "skipped": _sum(done, "skipped"),
            "rows": _sum(done, "rows"),
            "elapsed_s": round(elapsed, 1),
            "wall_s": round(wall_before + elapsed, 1),
            "seconds_left": round(elapsed / share - elapsed) if share and elapsed else None,
            "shards": done,
        }
        _write_json(progress_path, progress)
        return progress

    pool = multiprocessing.get_context("spawn").Pool(workers) if workers > 1 else None
    pending: deque[tuple[Counter[str], AsyncResult[dict[str, Any]]]] = deque()

    def collect(result: dict[str, Any], header: Counter[str]) -> None:
        key = f"{result.pop('index'):04d}"
        done[key] = result | {"header": dict(header), "commit": commit}
        progress = write_progress()
        rows = sum(progress["rows"].values())
        print(
            f"shard {key} done: {len(done)} shards, {progress['games_raw']:,} raw games,"
            f" {rows:,} rows, {progress['elapsed_s']:.0f} s, about"
            f" {progress['seconds_left'] or 0} s left",
            flush=True,
        )

    def submit(index: int, kept: list[bytes], header: Counter[str]) -> None:
        shard = _Shard(index, str(folder), tuple(g.decode() for g in kept))
        if pool is None:
            collect(_parse_shard(shard), header)
            return
        pending.append((header, pool.apply_async(_parse_shard, (shard,))))
        # At most workers + 1 shards wait in memory. Collect in order, so keys stay sorted.
        while pending and (len(pending) > workers or pending[0][1].ready()):
            counts, job = pending.popleft()
            collect(job.get(), counts)

    print(f"{len(done)} shards already done. Reading {url}", flush=True)
    write_progress()
    index, header = -1, Counter[str]()
    kept: list[bytes] = []
    reached_end = True
    try:
        for game in iter_games(_chunks(stream)):
            if limit_games is not None and state["games_raw"] >= limit_games:
                break
            if state["games_raw"] % shard_games == 0:
                if index >= 0 and f"{index:04d}" not in done:
                    submit(index, kept, header)
                index, kept, header = index + 1, [], Counter()
                if (
                    f"{index:04d}" not in done
                    and stop_after_s is not None
                    and _now() - started >= stop_after_s
                ):
                    state["stopped_early"], reached_end = True, False
                    index = -1
                    break
            state["games_raw"] += 1
            if f"{index:04d}" in done:
                continue
            reason = header_check(game)
            header[reason] += 1
            if reason == "kept":
                kept.append(game)
        if index >= 0 and f"{index:04d}" not in done:
            submit(index, kept, header)
        while pending:
            counts, job = pending.popleft()
            collect(job.get(), counts)
    finally:
        stream.close()
        if pool is not None:
            pool.close()
            pool.join()
    progress = write_progress()
    if not reached_end:
        print(f"{early_stop_note(progress)}. Rerun to continue.", flush=True)
        return 0
    if limit_games is None and stream.pos < stream.length:
        print(
            f"error: the stream ended at byte {stream.pos:,} of {stream.length:,}. Rerun to resume.",
            file=sys.stderr,
        )
        return 1
    if limit_games is None and expect_sha256 and stream.sha.hexdigest() != expect_sha256:
        print("error: the dump sha256 differs from the expected one.", file=sys.stderr)
        return 1
    manifest = {
        "month": month,
        "url": url,
        "positions_version": POSITIONS_VERSION,
        "filters": FILTERS,
        "phase_rule": PHASE_RULE,
        "shard_rule": SHARD_RULE,
        "split_rule": SPLIT_RULE_VERSION,
        "shard_games": shard_games,
        "limit_games": limit_games,
        "input": {
            "sha256": None if limit_games else stream.sha.hexdigest(),
            "expected_sha256": expect_sha256,
            "bytes": stream.length,
            "last_modified": stream.last_modified,
        },
        "git_commits": sorted({e["commit"] for e in done.values()}),
        "games_raw": progress["games_raw"],
        "header": progress["header"],
        "no_eval": progress["no_eval"],
        "games_kept": progress["header"].get("kept", 0),
        "skipped": progress["skipped"],
        "think_clamped": sum(e["clamped"] for e in done.values()),
        "rows": progress["rows"],
        "shards": len(done),
        "shard_s": round(sum(e["seconds"] for e in done.values()), 1),
        "wall_s": progress["wall_s"],
        "columns": SCHEMA.names,
    }
    _write_json(folder / "manifest.json", manifest)
    if mlruns_dir is not None:
        log_manifest(manifest, mlruns_dir)
    rows = sum(manifest["rows"].values())
    print(f"Done: {manifest['games_raw']:,} raw games, {rows:,} rows. Wrote {folder}.")
    return 0


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--month", required=True, help="dump month, for example 2026-10")
    parser.add_argument("--source", help="dump URL or local .pgn.zst (default: Lichess)")
    parser.add_argument("--out-dir", type=Path, default=DATA_DIR / "dumps", help="output")
    parser.add_argument("--shard-games", type=int, default=SHARD_GAMES, help="raw games/shard")
    parser.add_argument("--workers", type=int, default=2, help="parser processes (default 2)")
    parser.add_argument("--limit-games", type=int, help="read only the first N raw games")
    parser.add_argument("--stop-after-s", type=float, help="start no new shard after this")
    parser.add_argument("--commit", help="code commit. Skips the git checks (Kaggle)")
    parser.add_argument("--expect-sha256", help="required sha256 of the whole dump")
    parser.add_argument(
        "--allow-commit-change", action="store_true", help="resume shards of another commit"
    )
    parser.add_argument("--no-mlflow", action="store_true", help="skip the MLflow run")
    parser.add_argument("--mlruns-dir", type=Path, default=MLRUNS_DIR, help="MLflow store")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run the dump extraction from the command line.

    Returns:
        0 on success or a clean early stop, 1 when a check fails.
    """
    args = _parse_args(argv)
    if args.workers < 1 or args.shard_games < 1:
        print("error: --workers and --shard-games must be 1 or more.", file=sys.stderr)
        return 1
    return run(
        args.month,
        args.out_dir,
        source=args.source,
        shard_games=args.shard_games,
        workers=args.workers,
        limit_games=args.limit_games,
        stop_after_s=args.stop_after_s,
        commit=args.commit,
        expect_sha256=args.expect_sha256,
        allow_commit_change=args.allow_commit_change,
        mlruns_dir=None if args.no_mlflow else args.mlruns_dir,
    )


if __name__ == "__main__":
    raise SystemExit(main())
