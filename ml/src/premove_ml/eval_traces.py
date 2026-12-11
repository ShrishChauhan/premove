"""Stockfish classical eval term traces as weak concept labels (H5). Runs on Kaggle.

Stockfish 11 to 15 print one row per eval term with the `eval` command. This study traces
positions before and after real mistakes and finds which terms move on positional mistakes,
per rating band. G5d later checks the concept detectors against these weak labels.

The laptop builds one small input file (`--build`). The Kaggle kernel builds Stockfish 11 and 15
from the official tags under `/tmp`, runs them as separate processes and parses their text.
No Stockfish binary or code enters the repo.

    uv run --package premove-ml python -m premove_ml.eval_traces --build --dump-dir <d>
    uv run --package premove-ml python -m premove_ml.kaggle_run data --job traces
    uv run --package premove-ml python -m premove_ml.kaggle_run push --job traces
"""

import argparse
import contextlib
import functools
import json
import queue
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, NamedTuple, Protocol

import chess
import chess.engine
import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from premove_chess.concepts import backward_pawns, doubled_pawns, isolated_pawns, passed_pawns
from premove_chess.move_tags import MISTAKE_DROP
from premove_ml.paths import DATA_DIR, MLRUNS_DIR
from premove_ml.theme_features import _write_json

VERSION = "v1"
TAGS = ("sf_11", "sf_15")
"""Stockfish 11 is the last classical release, 15 the last with a classical eval."""
REPO = "https://github.com/official-stockfish/Stockfish.git"
BANDS = {"1200": (1200, 1300), "1600": (1600, 1700), "2000": (2000, 2100)}
PER_BAND = 3_400
CONTROLS_PER_BAND = 1_000
CONTROL_DROP = 2
"""A control move lost under this many win-chance points."""
MAX_EVAL_CP = 300
"""Balanced positions only, so the classical eval never takes its lazy exit."""
NODES = 100_000
LINE_PLIES = 6
MOVE_CP = 25
"""A term moves against the mover when its blended delta or gap is this low or lower."""
GATE_TERMS = 3
GATE_RATE = 0.10
NOT_CONCEPTS = ("material", "imbalance", "total")
POSITIONS_FILE = "h5-positions.parquet"
VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
FULL_NPM = 62
"""Non-pawn material of both sides at the start, in pawns."""

type Pair = tuple[int, int]
"""(MG, EG) in centipawns."""


class TermRow(NamedTuple):
    """One trace row. White and Black are None on rows that print `----`."""

    white: Pair | None
    black: Pair | None
    total: Pair


class Tracer(Protocol):
    """Answers `trace(fen)` with the raw `eval` text."""

    def trace(self, fen: str) -> str:
        """The raw `eval` text for one position."""
        ...

    def quit(self) -> None:
        """Stop the engine."""
        ...


# Parsing


def _name(label: str) -> str:
    name = label.strip().lower().replace(" ", "_")
    return "winnable" if name == "initiative" else name  # Stockfish 12 renamed it


def _pair(cell: str) -> Pair | None:
    if "-" * 4 in cell:
        return None
    mg, eg = cell.split()
    return round(float(mg) * 100), round(float(eg) * 100)


def parse_trace(text: str) -> dict[str, TermRow] | None:
    """Per-term rows of a Stockfish 11 to 15 `eval` table, in cp. None when in check.

    Both layouts split on `|`: the 11 rows have no outer bars, the 15 rows do.

    Raises:
        ValueError: The text has no term table.
    """
    if "none (in check)" in text:
        return None
    terms: dict[str, TermRow] = {}
    for line in text.splitlines():
        cells = line.strip().strip("|").split("|")
        if len(cells) != 4 or cells[0].strip() in ("", "Term") or "MG" in cells[1]:
            continue
        if cells[0].strip().startswith("-"):
            continue
        white, black, total = (_pair(c) for c in cells[1:])
        if total is None:
            raise ValueError(f"no total on trace row {line!r}")
        terms[_name(cells[0])] = TermRow(white, black, total)
    if "total" not in terms:
        raise ValueError("no eval term table in the engine output")
    return terms


def is_lazy(terms: Mapping[str, TermRow]) -> bool:
    """True when every mobility cell is zero: the eval stopped before the piece terms."""
    row = terms.get("mobility")
    return row is not None and all(p in (None, (0, 0)) for p in row)


# Phase, blend and deltas


def phase(board: chess.Board) -> float:
    """Non-pawn material of both sides over the starting amount, capped at 1."""
    pieces = board.piece_map().values()
    npm = sum(VALUES.get(p.piece_type, 0) for p in pieces if p.piece_type != chess.PAWN)
    return min(1.0, npm / FULL_NPM)


def blend(pair: Pair, p: float) -> float:
    """The MG and EG values mixed by phase: all MG at 1, all EG at 0."""
    return p * pair[0] + (1 - p) * pair[1]


def deltas(
    before: Mapping[str, TermRow], after: Mapping[str, TermRow], p: float, mover: chess.Color
) -> dict[str, int]:
    """Blended term change from before to after, from the mover's view, in cp."""
    sign = 1 if mover == chess.WHITE else -1
    return {
        t: round(sign * (blend(after[t].total, p) - blend(before[t].total, p)))
        for t in before
        if t in after
    }


# The material rule


def material(board: chess.Board, color: chess.Color) -> int:
    """Material of `color` minus the opponent's, in pawns."""
    own = sum(VALUES.get(p.piece_type, 0) for p in board.piece_map().values() if p.color == color)
    other = sum(VALUES.get(p.piece_type, 0) for p in board.piece_map().values() if p.color != color)
    return own - other


def short_line_end(board: chess.Board, line: Sequence[str], plies: int = LINE_PLIES) -> chess.Board:
    """The board after `plies` moves of the line, then on while the next move is a capture."""
    end = board.copy(stack=False)
    for i, uci in enumerate(line):
        move = chess.Move.from_uci(uci)
        if i >= plies and not end.is_capture(move):
            break
        end.push(move)
    return end


def is_positional(fen: str, best_line: Sequence[str], played_line: Sequence[str]) -> bool:
    """True when neither short line changes the mover's material balance."""
    board = chess.Board(fen)
    start = material(board, board.turn)
    return all(
        material(short_line_end(board, line), board.turn) == start
        for line in (best_line, played_line)
    )


# Concept detectors (G5a)


def weak_pawns(board: chess.Board, color: chess.Color) -> int:
    """Isolated, doubled and backward pawns of `color`. A pawn counts once per concept."""
    found = (*isolated_pawns(board), *doubled_pawns(board), *backward_pawns(board))
    return sum(p.color == color for p in found)


def passed_edge(board: chess.Board, color: chess.Color) -> int:
    """Passed pawns of `color` minus the opponent's."""
    return sum(1 if p.color == color else -1 for p in passed_pawns(board))


# Rates and the gate


def _rate(hits: int, n: int) -> float:
    return round(hits / n, 4) if n else 0.0


def term_rates(rows: Sequence[Mapping[str, Any]], version: str) -> dict[str, Any]:
    """Per group and band: n, and per term the against and moved rates and means.

    `against` and `moved` read the delta (before to after). `gap_against` reads the gap (played
    against best), over the rows that have one.
    """
    cells: dict[str, dict[str, list[Mapping[str, Any]]]] = {}
    for row in rows:
        traced = row["traces"].get(version)
        if row["group"] is not None and traced is not None:
            cells.setdefault(row["group"], {}).setdefault(row["band"], []).append(traced)
    out: dict[str, Any] = {}
    for group, bands in sorted(cells.items()):
        for band, traced in sorted(bands.items()):
            n = len(traced)
            terms = {}
            for term in traced[0]["delta"]:
                d = [t["delta"][term] for t in traced]
                g = [t["gap"][term] for t in traced if t["gap"] is not None]
                terms[term] = {
                    "against": _rate(sum(x <= -MOVE_CP for x in d), n),
                    "moved": _rate(sum(abs(x) >= MOVE_CP for x in d), n),
                    "mean_delta": round(sum(d) / n, 1),
                    "gap_against": _rate(sum(x <= -MOVE_CP for x in g), len(g)),
                    "mean_gap": round(sum(g) / len(g), 1) if g else 0.0,
                }
            out.setdefault(group, {})[band] = {"n": n, "terms": terms}
    return out


def lift(rates: Mapping[str, Any]) -> dict[str, dict[str, float | None]]:
    """The gap against rate on positional mistakes over the rate on quiet controls."""
    out: dict[str, dict[str, float | None]] = {}
    for band, cell in rates.get("positional", {}).items():
        control = rates.get("control", {}).get(band, {}).get("terms", {})
        out[band] = {}
        for term, stats in cell["terms"].items():
            base = control.get(term, {}).get("gap_against", 0.0)
            out[band][term] = round(stats["gap_against"] / base, 2) if base else None
    return out


def gate(rates: Mapping[str, Any]) -> dict[str, Any]:
    """Pass when every band has `GATE_TERMS` concept terms with a gap against rate of 10% or more."""
    bands = {
        band: sorted(
            t
            for t, s in cell["terms"].items()
            if t not in NOT_CONCEPTS and s["gap_against"] >= GATE_RATE
        )
        for band, cell in rates.get("positional", {}).items()
    }
    ok = bool(bands) and all(len(terms) >= GATE_TERMS for terms in bands.values())
    return {"pass": ok, "bands": bands}


def detector_check(rows: Sequence[Mapping[str, Any]], version: str) -> dict[str, Any]:
    """Against rates of the pawns and passed terms, split on the board detectors.

    Pawns: rows where the mover's weak pawns rose, and the rest. Passed: rows where the
    mover's passed pawn edge fell, and the rest. Positional mistakes only.
    """
    out: dict[str, Any] = {}
    for term, key, hit in (("pawns", "d_weak", 1), ("passed", "d_passed", -1)):
        split: dict[bool, list[int]] = {True: [], False: []}
        for row in rows:
            traced = row["traces"].get(version)
            if row["group"] == "positional" and traced is not None:
                split[row[key] * hit > 0].append(traced["delta"][term])
        out[term] = {
            "n_with": len(split[True]),
            "with": _rate(sum(x <= -MOVE_CP for x in split[True]), len(split[True])),
            "n_without": len(split[False]),
            "without": _rate(sum(x <= -MOVE_CP for x in split[False]), len(split[False])),
        }
    return out


# Engines


class TraceEngine:
    """A Stockfish process that answers `eval`. Classical eval: `Use NNUE` off when offered."""

    def __init__(self, command: Sequence[str]) -> None:
        """Start the process, read its name and switch NNUE off when the option exists."""
        self.proc = subprocess.Popen(
            list(command), stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1
        )
        self.name = ""
        nnue = False
        self._send("uci")
        for line in self._until(lambda s: s == "uciok"):
            if line.startswith("id name "):
                self.name = line[len("id name ") :]
            nnue |= line.startswith("option name Use NNUE ")
        if nnue:
            self._send("setoption name Use NNUE value false")
        self._send("isready")
        list(self._until(lambda s: s == "readyok"))

    def _send(self, command: str) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(command + "\n")
        self.proc.stdin.flush()

    def _until(self, last: Callable[[str], bool]) -> list[str]:
        assert self.proc.stdout is not None
        lines = []
        for raw in self.proc.stdout:
            line = raw.rstrip("\n")
            lines.append(line)
            if last(line.strip()):
                return lines
        raise RuntimeError(f"engine {self.name or 'process'} closed its output")

    def trace(self, fen: str) -> str:
        """The raw `eval` text for one position."""
        self._send(f"position fen {fen}")
        self._send("eval")
        ends = ("Total evaluation", "Final evaluation")
        return "\n".join(self._until(lambda s: s.startswith(ends)))

    def quit(self) -> None:
        """Stop the process."""
        with contextlib.suppress(OSError):
            self._send("quit")
        self.proc.wait(timeout=10)


def build_stockfish(tag: str, root: Path) -> Path:
    """Clone and build one Stockfish tag under `root`. Kaggle only, never in the repo."""
    folder = root / tag
    if not folder.exists():
        cmd = ["git", "clone", "-q", "--depth", "1", "--branch", tag, REPO, str(folder)]
        subprocess.run(cmd, check=True)
    make = ["make", "-C", str(folder / "src"), "-j4", "build", "ARCH=x86-64-modern"]
    subprocess.run(make, check=True, stdout=subprocess.DEVNULL)
    return folder / "src" / "stockfish"


# The run


def _read(path: Path, limit: int | None) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = pq.read_table(path).to_pylist()
    if limit is None:
        return rows
    seen: dict[tuple[str, str], int] = {}
    kept = []
    for row in rows:
        key = (row["kind"], row["band"])
        seen[key] = seen.get(key, 0) + 1
        if seen[key] <= limit:
            kept.append(row)
    return kept


def _pv(engine: Any, board: chess.Board, nodes: int) -> list[str]:
    info = engine.analyse(board, chess.engine.Limit(nodes=nodes), game=object())
    return [m.uci() for m in info.get("pv", [])]


def _search_all(
    rows: list[dict[str, Any]], workers: int, factory: Callable[[], Any], nodes: int
) -> None:
    """Add `best_line`, `played_line` and `group` to each row, one engine per worker."""
    engines: queue.Queue[Any] = queue.Queue()
    opened = [factory() for _ in range(workers)]
    for engine in opened:
        engines.put(engine)
    started = time.monotonic()

    def one(row: dict[str, Any]) -> None:
        board = chess.Board(row["fen"])
        after = board.copy(stack=False)
        after.push_uci(row["played"])
        engine = engines.get()
        try:
            best, reply = _pv(engine, board, nodes), _pv(engine, after, nodes)
        finally:
            engines.put(engine)
        row["best_line"], row["played_line"] = best, [row["played"], *reply]
        quiet = bool(best) and is_positional(row["fen"], best, row["played_line"])
        if row["kind"] == "mistake":
            row["group"] = "positional" if quiet else "tactical"
        else:
            row["group"] = "control" if quiet else None

    try:
        with ThreadPoolExecutor(workers) as pool:
            for done, _ in enumerate(pool.map(one, rows), 1):
                if done % 500 == 0 or done == len(rows):
                    took = time.monotonic() - started
                    print(f"searched {done} of {len(rows)}, {took:.0f} s", flush=True)
    finally:
        for engine in opened:
            with contextlib.suppress(Exception):
                engine.quit()


def _trace_rows(rows: list[dict[str, Any]], version: str, tracer: Tracer) -> dict[str, int]:
    """Add each row's deltas and gaps for one version. Returns the drop counts.

    A row drops when the position before or after the played move has no usable trace. The gap
    alone is None when the best move gives check or the best line is empty.
    """
    drops = {"check": 0, "lazy": 0, "no_gap": 0}
    for row in rows:
        board = chess.Board(row["fen"])
        played = board.copy(stack=False)
        played.push_uci(row["played"])
        before, after = (parse_trace(tracer.trace(b.fen())) for b in (board, played))
        alt = None
        if row["best_line"]:
            best = board.copy(stack=False)
            best.push_uci(row["best_line"][0])
            alt = parse_trace(tracer.trace(best.fen()))
        traced = None
        if before is None or after is None:
            drops["check"] += 1
        elif is_lazy(before) or is_lazy(after):
            drops["lazy"] += 1
        else:
            p = phase(board)
            gap = None if alt is None or is_lazy(alt) else deltas(alt, after, p, board.turn)
            drops["no_gap"] += gap is None
            traced = {"delta": deltas(before, after, p, board.turn), "gap": gap}
        row.setdefault("traces", {})[version] = traced
    return drops


def _add_detectors(row: dict[str, Any]) -> None:
    board = chess.Board(row["fen"])
    after = board.copy(stack=False)
    after.push_uci(row["played"])
    mover = board.turn
    row["d_weak"] = weak_pawns(after, mover) - weak_pawns(board, mover)
    row["d_passed"] = passed_edge(after, mover) - passed_edge(board, mover)


def _flat(row: Mapping[str, Any]) -> dict[str, Any]:
    keep = ("game_id", "ply", "band", "kind", "group", "played", "mover_elo", "drop")
    flat = {k: row[k] for k in keep} | {"d_weak": row["d_weak"], "d_passed": row["d_passed"]}
    flat["best_uci"] = row["best_line"][0] if row["best_line"] else None
    for version, traced in row["traces"].items():
        for kind, key in (("delta", "d"), ("gap", "g")):
            for term, value in ((traced or {}).get(kind) or {}).items():
                flat[f"{version}_{term}_{key}"] = value
    return flat


def run(
    positions: Path, out_dir: Path, workers: int, limit: int | None, commit: str,
    search_factory: Callable[[], Any], tracers: Mapping[str, Callable[[], Tracer]],
    nodes: int, engine_info: Mapping[str, Any],
) -> dict[str, Any]:  # fmt: skip
    """Search the short lines, trace every version and write the report, rows and manifest.

    Args:
        positions: `h5-positions.parquet` from `--build`.
        out_dir: Output root. Files go to `eval-traces-v1/` inside it.
        workers: Search engines in parallel. Traces run in one process per version.
        limit: Keep the first N rows per kind and band.
        commit: The code commit, for the manifest.
        search_factory: Opens one UCI engine for the short lines. Tests pass a fake.
        tracers: Version name to a factory of its trace engine. Tests pass fakes.
        nodes: Nodes per short-line search.
        engine_info: Engine identities for the manifest.

    Returns:
        The report.
    """
    started = time.monotonic()
    folder = out_dir / folder_name(limit)
    folder.mkdir(parents=True, exist_ok=True)
    rows = _read(positions, limit)
    _search_all(rows, workers, search_factory, nodes)
    for row in rows:
        _add_detectors(row)
    groups: dict[str, int] = {}
    for row in rows:
        if row["group"] is not None:
            groups[row["group"]] = groups.get(row["group"], 0) + 1
    report: dict[str, Any] = {
        "version": VERSION,
        "nodes": nodes,
        "move_cp": MOVE_CP,
        "counts": {"rows": len(rows), "groups": dict(sorted(groups.items()))},
        "versions": {},
    }
    for version, factory in tracers.items():
        tracer = factory()
        try:
            drops = _trace_rows(rows, version, tracer)
        finally:
            tracer.quit()
        rates = term_rates(rows, version)
        report["versions"][version] = {
            "drops": drops,
            "rates": rates,
            "lift": lift(rates),
            "gate": gate(rates),
            "detectors": detector_check(rows, version),
        }
        print(f"{version}: traced, drops {drops}", flush=True)
    _write_json(folder / "report.json", report)
    pq.write_table(pa.Table.from_pylist([_flat(r) for r in rows]), folder / "rows.parquet")
    manifest = {
        "version": VERSION,
        "commit": commit,
        "limit": limit,
        "workers": workers,
        "counts": {"rows": len(rows), **groups},
        "gates": {v: r["gate"]["pass"] for v, r in report["versions"].items()},
        "engine": dict(engine_info),
        "wall_s": round(time.monotonic() - started, 1),
    }
    _write_json(folder / "manifest.json", manifest)
    return report


def folder_name(limit: int | None) -> str:
    """The output folder: `eval-traces-v1`, or `eval-traces-v1-sample` for a limit run."""
    return f"eval-traces-{VERSION}" + ("" if limit is None else "-sample")


def log_manifest(manifest: Mapping[str, Any], mlruns_dir: Path) -> None:
    """Log one MLflow run in the `eval-traces` experiment from a finished manifest."""
    import mlflow

    from premove_ml.tracking import start_run

    with start_run("eval-traces", mlruns_dir):
        mlflow.log_params({"version": manifest["version"], "commit": manifest["commit"]})
        metrics = {f"n_{k}": v for k, v in manifest["counts"].items()}
        metrics |= {f"gate_{k}": float(v) for k, v in manifest["gates"].items()}
        mlflow.log_metrics(metrics)


# Laptop input


def build_positions(dump_dir: Path, out: Path) -> dict[str, int]:
    """Write `h5-positions.parquet`: mistakes and controls per band. Prints counts only."""
    from premove_ml.implicit_attempts import _drop

    out.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    for setting in ("memory_limit = '512MB'", "threads = 2", "enable_progress_bar = false"):
        con.execute(f"SET {setting}")
    con.execute(f"SET temp_directory = '{Path(tempfile.gettempdir()).as_posix()}/h5-duckdb'")
    source = (dump_dir / "*.parquet").as_posix()
    kept: list[dict[str, Any]] = []
    counts: dict[str, int] = {}
    for band, (lo, hi) in BANDS.items():
        rows = con.sql(
            f"""
            SELECT game_id, ply, fen_before AS fen, uci AS played, mover_elo,
                   eval_before_cp, eval_before_mate, eval_after_cp, eval_after_mate
            FROM read_parquet('{source}')
            WHERE speed = 'rapid' AND mover_elo >= ? AND mover_elo < ? AND ply >= 10
              AND hash(game_id) % 50 = 0 AND eval_before_mate IS NULL
              AND abs(eval_before_cp) <= ?
              AND (eval_after_cp IS NOT NULL OR eval_after_mate IS NOT NULL)
            ORDER BY md5(game_id || ply)
            """,
            params=[lo, hi, MAX_EVAL_CP],
        ).to_arrow_table()
        want = {"mistake": PER_BAND, "control": CONTROLS_PER_BAND}
        games: dict[str, set[str]] = {kind: set() for kind in want}
        for row in rows.to_pylist():
            drop = _drop(row | {"fen_before": row["fen"]})
            kind = None if drop is None else "mistake" if drop >= MISTAKE_DROP else None
            if drop is not None and drop < CONTROL_DROP:
                kind = "control"
            if kind is None or row["game_id"] in games[kind] or len(games[kind]) >= want[kind]:
                continue
            board = chess.Board(row["fen"])
            if board.is_check():
                continue
            board.push_uci(row["played"])
            if board.is_check():
                continue
            games[kind].add(row["game_id"])
            keep = ("game_id", "ply", "fen", "played", "mover_elo")
            kept.append({k: row[k] for k in keep} | {"band": band, "kind": kind, "drop": drop})
            if all(len(games[k]) >= want[k] for k in want):
                break
        counts |= {f"{band}_{kind}": len(ids) for kind, ids in games.items()}
    pq.write_table(pa.Table.from_pylist(kept), out / POSITIONS_FILE)
    return counts


def open_native(path: Path) -> chess.engine.SimpleEngine:
    """Start a native Stockfish for the short lines: 1 thread, 64 MB hash."""
    engine = chess.engine.SimpleEngine.popen_uci(str(path))
    engine.configure({"Threads": 1, "Hash": 64})
    return engine


def main(argv: Sequence[str] | None = None) -> int:
    """Build the input on the laptop (`--build`), or run the study on Kaggle."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--build", action="store_true", help="write the input file and stop")
    parser.add_argument("--dump-dir", type=Path, help="dump positions v2 month (build)")
    parser.add_argument("--positions", type=Path, default=DATA_DIR / "traces" / "inputs-v1")
    parser.add_argument("--out-dir", type=Path, default=DATA_DIR / "traces")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--limit", type=int, help="first N rows per kind and band")
    parser.add_argument("--commit", help="code commit (the Kaggle kernel passes it)")
    parser.add_argument("--engine", type=Path, help="Stockfish for the short lines")
    parser.add_argument("--build-dir", type=Path, help="Kaggle: build the traced tags here")
    parser.add_argument("--sf", default=",".join(TAGS), help="tags to trace, comma separated")
    parser.add_argument("--nodes", type=int, default=NODES)
    parser.add_argument("--no-mlflow", action="store_true", help="skip the MLflow run")
    args = parser.parse_args(argv)
    if args.build:
        if not args.dump_dir:
            print("error: --build needs --dump-dir.", file=sys.stderr)
            return 1
        counts = build_positions(args.dump_dir, args.positions)
        print(f"Wrote {counts} to {args.positions}.")
        return 0
    if args.build_dir is None:
        print("error: pass --build-dir. Stockfish 11 and 15 build on Kaggle only.", file=sys.stderr)
        return 1
    if args.engine is None or not args.engine.exists():
        print(f"error: no engine at {args.engine}.", file=sys.stderr)
        return 1
    positions = args.positions
    if positions.is_dir():
        positions = positions / POSITIONS_FILE
    binaries = {t.replace("_", ""): build_stockfish(t, args.build_dir) for t in args.sf.split(",")}
    tracers = {v: functools.partial(TraceEngine, [str(b)]) for v, b in binaries.items()}
    search = open_native(args.engine)
    info: dict[str, Any] = {"short_lines": search.id.get("name")}
    search.quit()
    for version, make in tracers.items():
        tracer = make()
        info[version] = tracer.name
        tracer.quit()
    commit = args.commit
    if commit is None:
        from premove_ml.theme_features import _code_state

        commit = _code_state()[0]
    report = run(
        positions, args.out_dir, args.workers, args.limit, commit,
        lambda: open_native(args.engine), tracers, args.nodes, info,
    )  # fmt: skip
    folder = args.out_dir / folder_name(args.limit)
    if not args.no_mlflow:
        log_manifest(json.loads((folder / "manifest.json").read_text("utf-8")), MLRUNS_DIR)
    print(f"Counts {report['counts']}. Report in {folder / 'report.json'}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
