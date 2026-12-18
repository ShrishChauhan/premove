"""c9 shape E play-it-out gate: Maia-2 at the user's rating against Maia-2 at rating +200.

The laptop finds slide starts in dump games with the `slide_audit` rules (`--build`). Kaggle
plays three arms from each start, 16 plies each: user (Maia-2 at R against R + 200), swap
(ratings swapped) and best (Stockfish against R + 200). Round 2: the R + 200 side plays
Maia-2's top move, the R side samples. Depth 12 scores the start and the end. See
`plans/c9f-play-it-out.md`.

    uv run --package premove-ml python -m premove_ml.playout_audit --build --dump <positions-v2>
    uv run --package premove-ml python -m premove_ml.kaggle_run push --job playout --user <name>
"""

import argparse
import json
import random
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from statistics import mean, stdev
from typing import Any

import chess
import chess.engine

from premove_ml.human_optimal import MaiaFn, _engine_setup, _fake_maia, open_maia, wilson
from premove_ml.paths import DATA_DIR, MLRUNS_DIR
from premove_ml.slide_audit import BANDS, Row, _load, pick, sides
from premove_ml.theme_features import _write_json
from premove_ml.two_futures_audit import _win

VERSION = "v2"
STARTS_FILE = "c9e-starts.json"
BUCKET = 18
SEED = 18
"""Fresh sample. Buckets 6 to 15, 17 and 20 went to earlier rounds."""
PER_BAND = 25
GAP = 200
PLIES = 16
"""8 moves for each side."""
DEPTH = 12
GAIN_MIN = 5.0
"""Gate: the R + 200 side's mean win-chance gain over the user and swap arms."""
HOLD_MIN = -2.0
"""Gate: the mover's mean change when Stockfish plays it against R + 200."""

type MoveFn = Callable[[chess.Board], chess.Move]
type ScoreFn = Callable[[chess.Board, chess.Color], float]


def real_plies(rows: Sequence[Row], game: str, first: int, last: int) -> list[dict[str, Any]]:
    """The source game's moves from the first own move to the reply after the last one.

    Each ply holds the mover's and the opponent's ratings, for the Maia-2 realism count.
    """
    plies = {r[1]: r for r in rows if r[0] == game}
    out = []
    for ply in range(first, last + 2):
        row = plies.get(ply)
        other = plies.get(ply + 1) or plies.get(ply - 1)
        if row is None or other is None:
            continue
        out.append({"fen": row[2], "uci": row[3], "elo_self": row[5], "elo_oppo": other[5]})
    return out


def build_starts(dump: Path, month: str, per_band: int = PER_BAND) -> list[dict[str, Any]]:
    """One slide start per game, `per_band` games per band, with the source plies."""
    out = []
    for band, (low, high) in BANDS.items():
        rows = _load(dump, month, BUCKET, low, high, SEED)
        found = pick(sides(rows, low, high), SEED)
        print(f"band {band}: games {len({r[0] for r in rows})}, with a slide {len(found)}")
        for game, slide in found[:per_band]:
            out.append(
                {
                    "game_id": game,
                    "band": band,
                    "rating": low,
                    "first_ply": slide.first_ply,
                    "last_ply": slide.last_ply,
                    "start_fen": slide.start_fen,
                    "dump_net": round(slide.net, 1),
                    "real": real_plies(rows, game, slide.first_ply, slide.last_ply),
                }
            )
    return out


def sample_move(odds: Mapping[str, float], rng: random.Random) -> str:
    """One move drawn by its odds. Moves in UCI order, so a seed repeats the draw."""
    moves = sorted(odds)
    point = rng.random() * sum(odds.values())
    for move in moves:
        point -= odds[move]
        if point < 0:
            return move
    return moves[-1]


def maia_player(maia: MaiaFn, elo_self: int, elo_oppo: int, rng: random.Random) -> MoveFn:
    """A side that samples Maia-2's odds at its own rating against the other's."""
    return lambda board: chess.Move.from_uci(
        sample_move(maia(board.fen(), elo_self, elo_oppo), rng)
    )


def maia_top(maia: MaiaFn, elo_self: int, elo_oppo: int) -> MoveFn:
    """A side that plays Maia-2's most likely move. A tie goes to the first move in UCI order."""

    def move(board: chess.Board) -> chess.Move:
        odds = maia(board.fen(), elo_self, elo_oppo)
        return chess.Move.from_uci(min(odds, key=lambda m: (-odds[m], m)))

    return move


def playout(board: chess.Board, mover: MoveFn, partner: MoveFn) -> list[chess.Move]:
    """`PLIES` plies from `board`, or fewer when the game ends. The side to move is the mover."""
    board = board.copy(stack=False)
    color = board.turn
    moves: list[chess.Move] = []
    while len(moves) < PLIES and not board.is_game_over():
        move = (mover if board.turn == color else partner)(board)
        board.push(move)
        moves.append(move)
    return moves


def play_start(
    start: Mapping[str, Any], maia: MaiaFn, best: MoveFn, score: ScoreFn, seed: int = SEED
) -> dict[str, Any]:
    """Three arms from one start, each scored as the mover's win-chance change.

    The R + 200 side plays Maia-2's top move in every arm. The R side samples.
    """
    board = chess.Board(start["start_fen"])
    color = board.turn
    low, high = start["rating"], start["rating"] + GAP
    begin = score(board, color)

    def rng(arm: str) -> random.Random:
        return random.Random(f"{seed}:{start['game_id']}:{arm}")

    sides_by_arm: dict[str, tuple[MoveFn, MoveFn]] = {
        "user": (maia_player(maia, low, high, rng("u")), maia_top(maia, high, low)),
        "swap": (maia_top(maia, high, low), maia_player(maia, low, high, rng("q"))),
        "best": (best, maia_top(maia, high, low)),
    }
    arms: dict[str, dict[str, Any]] = {}
    for arm, (mover, partner) in sides_by_arm.items():
        moves = playout(board, mover, partner)
        end = board.copy(stack=False)
        for move in moves:
            end.push(move)
        end_win = score(end, color)
        arms[arm] = {
            "line": board.variation_san(moves),
            "plies": len(moves),
            "end_win": round(end_win, 1),
            "change": round(end_win - begin, 1),
            "end_fen": end.fen(),
        }
    hits = 0
    for ply in start["real"]:
        odds = maia(ply["fen"], ply["elo_self"], ply["elo_oppo"])
        hits += max(odds, key=lambda m: odds[m]) == ply["uci"]
    keys = ("game_id", "band", "rating", "first_ply", "start_fen", "dump_net")
    return {k: start[k] for k in keys if k in start} | {
        "start_win": round(begin, 1),
        "arms": arms,
        "user_vs_best": round(arms["user"]["end_win"] - arms["best"]["end_win"], 1),
        "real_hits": hits,
        "real_n": len(start["real"]),
    }


def summarize(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The gate numbers and the reported ones."""
    partner = {b: [-r["arms"]["user"]["change"] for r in rows if r["band"] == b] for b in BANDS}
    gains = [-r["arms"]["user"]["change"] for r in rows]
    paired = [(r["arms"]["swap"]["change"] - r["arms"]["user"]["change"]) / 2 for r in rows]
    vs_best = {b: [r["user_vs_best"] for r in rows if r["band"] == b] for b in BANDS}
    hits, n = sum(r["real_hits"] for r in rows), sum(r["real_n"] for r in rows)
    low, high = wilson(hits, n)
    return {
        "starts": len(rows),
        "strong_gain": round(mean(gains + [r["arms"]["swap"]["change"] for r in rows]), 2),
        "strong_gain_se": round(stdev(paired) / len(paired) ** 0.5, 2) if len(rows) > 1 else None,
        "best_change": round(mean(r["arms"]["best"]["change"] for r in rows), 2),
        "partner_gain": {"all": round(mean(gains), 2)}
        | {b: round(mean(v), 2) for b, v in partner.items() if v},
        "user_vs_best": {"all": round(mean(r["user_vs_best"] for r in rows), 2)}
        | {b: round(mean(v), 2) for b, v in vs_best.items() if v},
        "partner_gain_5_share": round(sum(g >= GAIN_MIN for g in gains) / len(gains), 3),
        "game_over": {
            a: sum(r["arms"][a].get("plies", PLIES) < PLIES for r in rows)
            for a in ("user", "swap", "best")
        },
        "realism": {"top1": round(hits / n, 3) if n else None, "n": n, "ci95": [low, high]},
    }


def gate(summary: Mapping[str, Any]) -> dict[str, Any]:
    """Pass when R + 200 gains 5 points on average and best play holds to -2."""
    gain = summary["strong_gain"] >= GAIN_MIN
    hold = summary["best_change"] >= HOLD_MIN
    return {"gain_pass": gain, "hold_pass": hold, "pass": gain and hold}


def run(
    starts: Sequence[Mapping[str, Any]],
    out_dir: Path,
    limit: int | None,
    commit: str,
    maia: MaiaFn,
    engine: chess.engine.SimpleEngine,
) -> dict[str, Any]:
    """Play every start with one engine. Write rows, report and manifest. Returns the report."""
    limit_depth = chess.engine.Limit(depth=DEPTH)

    def best(board: chess.Board) -> chess.Move:
        pv = engine.analyse(board, limit_depth, game=object()).get("pv", [])
        return pv[0] if pv else next(iter(board.legal_moves))

    def score(board: chess.Board, color: chess.Color) -> float:
        return _win(board, engine, color)

    chosen = starts if limit is None else starts[:limit]
    rows = []
    for i, start in enumerate(chosen, 1):
        rows.append(play_start(start, maia, best, score))
        print(f"{i}/{len(chosen)} {start['game_id']}", flush=True)
    summary = summarize(rows)
    report = {"summary": summary, "gate": gate(summary)}
    folder = out_dir / (f"playout-{VERSION}" + ("" if limit is None else "-sample"))
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "rows.json").write_text(json.dumps(rows, indent=1), newline="\n")
    _write_json(folder / "report.json", report)
    manifest = {"version": VERSION, "commit": commit, "seed": SEED, "bucket": BUCKET} | report
    _write_json(folder / "manifest.json", manifest)
    return report


def log_manifest(manifest: Mapping[str, Any], mlruns_dir: Path) -> None:
    """Log one MLflow run in the `play-it-out` experiment from a finished manifest."""
    import mlflow

    from premove_ml.tracking import start_run

    summary = manifest["summary"]
    with start_run("play-it-out", mlruns_dir):
        mlflow.log_params({"version": manifest["version"], "commit": manifest["commit"]})
        mlflow.log_metrics(
            {
                "starts": summary["starts"],
                "strong_gain": summary["strong_gain"],
                "best_change": summary["best_change"],
                "partner_gain": summary["partner_gain"]["all"],
                "user_vs_best": summary["user_vs_best"]["all"],
                "gate_pass": float(manifest["gate"]["pass"]),
            }
        )


def main(argv: Sequence[str] | None = None) -> int:
    """Build the starts on the laptop (`--build`), or play them (Kaggle, or `--limit`)."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--build", action="store_true", help="write the starts and stop")
    parser.add_argument("--dump", type=Path, help="dump positions v2 folder (build)")
    parser.add_argument("--month", default="2026-11")
    parser.add_argument("--starts", type=Path, default=DATA_DIR / "playout" / "inputs-v1")
    parser.add_argument("--out-dir", type=Path, default=DATA_DIR / "playout")
    parser.add_argument("--workers", type=int, default=1, help="accepted, the run is serial")
    parser.add_argument("--limit", type=int, help="first N starts")
    parser.add_argument("--commit", help="code commit (the Kaggle kernel passes it)")
    parser.add_argument("--engine", type=Path, help="Stockfish binary or the product .js build")
    parser.add_argument("--fake-maia", action="store_true", help="uniform Maia, laptop only")
    parser.add_argument("--no-mlflow", action="store_true", help="skip the MLflow run")
    args = parser.parse_args(argv)
    starts_path = args.starts if args.starts.suffix == ".json" else args.starts / STARTS_FILE
    if args.build:
        if args.dump is None:
            print("error: --build needs --dump.", file=sys.stderr)
            return 1
        starts = build_starts(args.dump, args.month)
        starts_path.parent.mkdir(parents=True, exist_ok=True)
        starts_path.write_text(json.dumps(starts, indent=1), newline="\n")
        print(f"Wrote {len(starts)} starts to {starts_path}.")
        return 0
    if args.engine is None or not args.engine.exists():
        print(f"error: no engine at {args.engine}.", file=sys.stderr)
        return 1
    commit = args.commit
    if commit is None:
        from premove_ml.theme_features import _code_state

        commit = _code_state()[0]
    factory, _ = _engine_setup(args.engine)
    maia = _fake_maia if args.fake_maia else open_maia()
    engine = factory()
    try:
        starts = json.loads(starts_path.read_text("utf-8"))
        report = run(starts, args.out_dir, args.limit, commit, maia, engine)
    finally:
        engine.quit()
    if not args.no_mlflow:
        folder = args.out_dir / (f"playout-{VERSION}" + ("" if args.limit is None else "-sample"))
        log_manifest(json.loads((folder / "manifest.json").read_text("utf-8")), MLRUNS_DIR)
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
