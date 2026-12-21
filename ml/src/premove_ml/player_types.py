"""Player types study: which style measures repeat, and do players form groups?

Reads `player-games.parquet` from `player_games`. The rules were fixed before the first run
(model card, Rules). Only build and validation players are read here. The test players wait for
the final classifier.

    uv run --package premove-ml python -m premove_ml.kaggle_run push --job types --user <name>
"""

import argparse
import json
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pyarrow as pa
from joblib import Parallel, delayed
from sklearn.cluster import KMeans

from premove_ml import player_clusters as pc
from premove_ml import player_styles as ps
from premove_ml.paths import DATA_DIR, MLRUNS_DIR

VERSION = "v2"
"""v2 turns the measures into unrelated axes and tests groups on 40 games per player."""
GAMES_FILE = "player-games.parquet"
OUT_DIR = DATA_DIR / "player-types"
GROUP_KS = [2, 3, 4, 5, 6, 8, 10, 12, 16]
TYPE_KS = list(range(3, 17))
GROUP_GAMES = 40
NULLS = 20
CLIP = 3.0
FIT_PLAYERS = 6000
"""Players per archetype fit. More players do not move the corners and cost time."""
REPEAT_GAMES = (20, 30, 50, 100)
MIN_PLAYERS = 100
"""A check with fewer players than this is left out."""


def _round(x: Any, digits: int = 3) -> Any:
    return np.round(np.asarray(x, float), digits).tolist()


def reliability(
    games: ps.Games, values: np.ndarray, rank: np.ndarray, who: Mapping[str, np.ndarray]
) -> dict[str, Any]:
    """Split-half correlations per measure, and October against November."""
    players = len(games.ids)
    out: dict[str, Any] = {"measures": list(games.names)}
    for split, mask in who.items():
        for half in (10, 20, 50):
            r, n = ps.split_half(games.player, values, rank, mask, half)
            out[f"{split}_half_{half}"] = {"players": n, "r": _round(r)}
        months = [games.month == m for m in np.unique(games.month)[:2]]
        enough = mask.copy()
        for m in months:
            enough &= np.bincount(games.player[m], minlength=players) >= 20
        a, b = (ps.player_means(games.player, values, m, players)[enough] for m in months)
        out[f"{split}_months"] = {"players": int(enough.sum()), "r": _round(ps.correlation(a, b))}
    return out


def varimax(loadings: np.ndarray, rounds: int = 200) -> np.ndarray:
    """Rotation that makes each axis load on few measures (Kaiser 1958)."""
    turn = np.eye(loadings.shape[1])
    for _ in range(rounds):
        a = loadings @ turn
        u, _, vt = np.linalg.svd(loadings.T @ (a**3 - a * (a**2).mean(axis=0)))
        turn = u @ vt
    return np.asarray(turn)


class Space:
    """Style space: a few unrelated axes with unit variance, learned from the build players.

    The kept measures are scaled, clipped and null at the mean. The axes are their principal
    components with eigenvalue 1 or more (Kaiser's rule), after a varimax rotation. Related
    measures, such as the five clock ones, then count once.
    """

    def __init__(self, build: np.ndarray, keep: np.ndarray) -> None:
        """Learn the scale from the build players' means."""
        self.keep = keep
        self.mean = np.nanmean(build[:, keep], axis=0)
        self.sd = np.nanstd(build[:, keep], axis=0)
        values, vectors = np.linalg.eigh(np.corrcoef(self.scaled(build).T))
        big = values >= min(1.0, values[-1])
        root = np.sqrt(values[big])
        turn = varimax(vectors[:, big] * root)
        self.loadings = vectors[:, big] * root @ turn
        self.weights = vectors[:, big] / root @ turn

    def scaled(self, means: np.ndarray) -> np.ndarray:
        """The kept measures in build-player standard deviations."""
        z = (means[:, self.keep] - self.mean) / self.sd
        return np.nan_to_num(np.clip(z, -CLIP, CLIP), nan=0.0)

    def __call__(self, means: np.ndarray) -> np.ndarray:
        """Place players in the space."""
        return np.asarray(self.scaled(means) @ self.weights)


def _group_scores(a: np.ndarray, b: np.ndarray) -> dict[str, list[float]]:
    return {
        "strength": [pc.prediction_strength(a, b, k) for k in GROUP_KS],
        "gain": pc.mixture_gain(a, b, GROUP_KS),
        "valley": [pc.valley(a, k) for k in GROUP_KS],
    }


def group_checks(build: np.ndarray, held: np.ndarray, jobs: int) -> dict[str, Any]:
    """Prediction strength, mixture gain and valley, each against copula nulls without groups."""
    rng = np.random.default_rng(ps.SEED)
    pairs = [(build, held)]
    for _ in range(NULLS):
        fakes = (pc.copula_null(build, len(x), rng) for x in (build, held))
        pairs.append((next(fakes), next(fakes)))
    real, *nulls = Parallel(n_jobs=jobs)(delayed(_group_scores)(a, b) for a, b in pairs)
    best = {"strength": np.max, "gain": np.max, "valley": np.min}
    out: dict[str, Any] = {"players": [len(build), len(held)], "ks": GROUP_KS}
    beats = np.array(real["strength"]) >= 0.8
    for name, pick in best.items():
        null = np.array([n[name] for n in nulls])
        limit = pick(null, axis=0)
        out[name] = _round(real[name])
        out[f"null_{name}_mean"] = _round(null.mean(axis=0))
        out[f"null_{name}_best"] = _round(limit)
        beats &= np.array(real[name]) < limit if name == "valley" else np.array(real[name]) > limit
    out["real_groups"] = [k for k, ok in zip(GROUP_KS, beats, strict=True) if ok]
    return out


def _fit_types(method: str, x: np.ndarray, k: int, seed: int) -> np.ndarray:
    if method == "archetypes":
        return pc.archetypes(x, k, seed=seed)
    return np.asarray(KMeans(k, n_init=10, random_state=seed).fit(x).cluster_centers_)


def final_types(method: str, build: np.ndarray, k: int) -> np.ndarray:
    """The type positions that the study reports and the classifier uses."""
    order = np.random.default_rng(ps.SEED).permutation(len(build))
    return _fit_types(method, build[order[: 2 * FIT_PLAYERS]], k, ps.SEED)


def assign(method: str, x: np.ndarray, types: np.ndarray) -> np.ndarray:
    """Type per player: the largest share of the mix, or the nearest centre."""
    if method == "archetypes":
        return np.asarray(pc.mix_weights(x, types).argmax(axis=1))
    return np.asarray(((x[:, None] - types[None]) ** 2).sum(axis=2).argmin(axis=1))


def type_checks(
    method: str,
    k: int,
    build: np.ndarray,
    held: np.ndarray,
    halves: Mapping[int, tuple[np.ndarray, np.ndarray]],
) -> dict[str, Any]:
    """Do two halves of the players give the same types, and does a player keep their type?"""
    order = np.random.default_rng(ps.SEED).permutation(len(build))
    middle = len(order) // 2
    one, two = (
        _fit_types(method, build[part[:FIT_PLAYERS]], k, ps.SEED + i)
        for i, part in enumerate((order[:middle], order[middle:]))
    )
    types = final_types(method, build, k)
    share = np.bincount(assign(method, held, types), minlength=k) / len(held)
    same = {}
    for n, (a, b) in halves.items():
        ta, tb = assign(method, a, types), assign(method, b, types)
        pa, pb = (np.bincount(t, minlength=k) / len(t) for t in (ta, tb))
        agree, chance = float((ta == tb).mean()), float(pa @ pb)
        same[str(n)] = {"players": len(ta), "same": round(agree, 3), "chance": round(chance, 3)}
    r = pc.match(one, two)[1]
    return {
        "method": method,
        "k": k,
        "match_mean": round(float(r.mean()), 3),
        "match_min": round(float(r.min()), 3),
        "smallest_share": round(float(share.min()), 3),
        "explained": round(pc.explained(held, types), 3) if method == "archetypes" else None,
        "same_type": same,
        "types": _round(types, 2),
        "share": _round(share),
    }


def discover(table: Path, out: Path, jobs: int) -> dict[str, Any]:
    """Run every check and write `player-means.parquet`. Returns the report."""
    games = ps.load(table)
    players = len(games.ids)
    split = np.array([ps.split_of_player(i) for i in games.ids])
    who = {s: split == s for s in ps.SPLITS[:2]}
    values = ps.adjust(games, who["build"][games.player])
    rank = ps.shuffled_rank(games.player)
    rel = reliability(games, values, rank, who)
    keep = np.array(rel[f"build_half_{ps.HALF}"]["r"]) >= ps.MIN_RELIABILITY
    everything = np.ones(len(values), bool)
    means = ps.player_means(games.player, values, everything, players)
    count = np.bincount(games.player, minlength=players)
    elo = np.bincount(games.player, games.elo, players) / count
    space = Space(means[who["build"]], keep)
    z = space(means)
    names = [n for n, k in zip(games.names, keep, strict=True) if k]
    b_z, b_elo = z[who["build"]], elo[who["build"]]
    report: dict[str, Any] = {
        "games": len(values),
        "players": {split: int(m.sum()) for split, m in who.items()},
        "reliability": rel,
        "kept": names,
        "loadings": _round(space.loadings, 2),
        "axis_elo_r": _round([np.corrcoef(b_z[:, j], b_elo)[0, 1] for j in range(z.shape[1])]),
    }
    few = rank < GROUP_GAMES
    enough = count >= GROUP_GAMES
    forty = space(ps.player_means(games.player, values, few, players))
    pair = [forty[who[s] & enough] for s in ps.SPLITS[:2]]
    if min(map(len, pair)) >= MIN_PLAYERS:
        report["groups"] = group_checks(pair[0], pair[1], jobs)
    halves = {}
    for n in REPEAT_GAMES:
        mask = who["validation"] & (count >= 2 * n)
        if mask.sum() < MIN_PLAYERS:
            continue
        halves[n] = tuple(
            space(ps.player_means(games.player, values, (rank >= lo) & (rank < lo + n), players))[
                mask
            ]
            for lo in (0, n)
        )
    report["axis_repeat"] = {str(n): _round(ps.correlation(a, b)) for n, (a, b) in halves.items()}
    report["types"] = Parallel(n_jobs=jobs)(
        delayed(type_checks)(m, k, z[who["build"]], z[who["validation"]], halves)
        for m in ("archetypes", "kmeans")
        for k in TYPE_KS
    )
    seen = who["build"] | who["validation"]
    columns = {
        "mover_id": games.ids[seen],
        "split": split[seen],
        "games": count[seen],
        "elo": elo[seen],
    }
    columns |= {f"axis_{j + 1}": z[seen, j] for j in range(z.shape[1])}
    with duckdb.connect() as con:
        con.register("means", pa.table(columns))
        con.execute(f"copy (select * from means) to '{(out / 'player-means.parquet').as_posix()}'")
    return report


def log_manifest(manifest: Mapping[str, Any], mlruns_dir: Path) -> None:
    """Log one MLflow run in the `player-types` experiment from a finished report."""
    import mlflow

    from premove_ml.tracking import start_run

    with start_run("player-types", mlruns_dir):
        mlflow.log_params({"version": manifest["version"], "commit": manifest["commit"]})
        mlflow.log_params({"kept": ",".join(manifest["kept"])[:500]})
        mlflow.log_metrics({"games": manifest["games"], "measures_kept": len(manifest["kept"])})
        mlflow.log_dict(dict(manifest), "report.json")


def main(argv: list[str] | None = None) -> int:
    """Run the discovery study and write `manifest.json`."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--games", type=Path, required=True, help="player-games.parquet")
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--commit", default="unknown")
    parser.add_argument("--no-mlflow", action="store_true")
    parser.add_argument("--mlruns-dir", type=Path, default=MLRUNS_DIR)
    args = parser.parse_args(argv)
    if not args.games.exists():
        print(f"error: {args.games} is missing. Run player_games first.", file=sys.stderr)
        return 1
    out = args.out_dir / f"discover-{VERSION}"
    out.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    report = {"version": VERSION, "commit": args.commit, **discover(args.games, out, args.workers)}
    report["seconds"] = round(time.perf_counter() - started, 1)
    text = json.dumps(report) + "\n"
    (out / "manifest.json").write_text(text, "utf-8", newline="\n")
    print(f"{report['games']} games, kept {report['kept']}, {report['seconds']} s")
    if not args.no_mlflow:
        log_manifest(report, args.mlruns_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
