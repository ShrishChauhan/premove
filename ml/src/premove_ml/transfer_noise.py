"""Transfer noise: how much a player's miss rate moves with no training at all (H2).

The transfer check (D7) says a user's misses fell in real games. On non-users the true change
is zero, so any change this module measures is noise. It reads implicit attempts v1 for
2026-10 and 2026-11 and reports:

- Weekly miss rate per theme, over everyone.
- Noise floor: the spread of a player's change in miss rate from weeks 0-3 (window A) to
  weeks 4-7 (window B), per games-per-week bucket.
- Power: the chance a one-player test sees a real drop of 5 or 10 points.
- Placebo: fake users matched to controls by band and baseline. The estimate should be zero.
- CUPED: a 5-point effect estimated plainly and with window A as the covariate.

Rates are in points (0 to 100). Every simulation uses a fixed seed.

Usage:
    uv run --package premove-ml python -m premove_ml.transfer_noise
"""

import argparse
import json
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from premove_ml.paths import DATA_DIR

VERSION = "v1"
START = datetime(2026, 10, 1, tzinfo=UTC)
WEEKS = 8
MONTHS = ("2026-10", "2026-11")
OUT_DIR = DATA_DIR / "transfer"
ALPHA = 0.05
SEED = 20261209
EDGES = (1.0, 2.0, 4.0)
"""Games-per-week bucket edges: under 1, 1 to 2, 2 to 4, 4 and more."""
LABELS = ("<1", "1-2", "2-4", "4+")

type Rng = np.random.Generator


@dataclass(frozen=True)
class Players:
    """Per player: attempts and misses in windows A and B, games per week, band."""

    n_a: np.ndarray
    m_a: np.ndarray
    n_b: np.ndarray
    m_b: np.ndarray
    games_per_week: np.ndarray
    band: np.ndarray

    def both(self) -> "Players":
        """Players with attempts in both windows."""
        keep = (self.n_a > 0) & (self.n_b > 0)
        return Players(*(getattr(self, f)[keep] for f in self.__dataclass_fields__))

    def change(self) -> np.ndarray:
        """Miss rate in B minus A, in points. Needs attempts in both windows."""
        return np.asarray(100 * (self.m_b / self.n_b - self.m_a / self.n_a), float)


def windows(week: np.ndarray) -> np.ndarray:
    """0 for weeks 0-3 (A), 1 for weeks 4-7 (B), -1 outside the 8 weeks."""
    return np.where((week >= 0) & (week < WEEKS), week // (WEEKS // 2), -1)


def players(
    player: np.ndarray, week: np.ndarray, found: np.ndarray, game: np.ndarray, band: np.ndarray
) -> Players:
    """Aggregate attempt rows to players, in order of first appearance."""
    ids, first, index = np.unique(player, return_index=True, return_inverse=True)
    order = np.argsort(first)
    rank = np.empty_like(order)
    rank[order] = np.arange(len(ids))
    index = rank[index]
    win = windows(week)
    miss = ~found

    def count(mask: np.ndarray) -> np.ndarray:
        return np.bincount(index[mask], minlength=len(ids))

    inside = win >= 0
    pairs = {(i, g) for i, g in zip(index[inside], game[inside], strict=True)}
    games = np.bincount([i for i, _ in pairs], minlength=len(ids)) if pairs else np.zeros(len(ids))
    return Players(
        n_a=count(win == 0),
        m_a=count((win == 0) & miss),
        n_b=count(win == 1),
        m_b=count((win == 1) & miss),
        games_per_week=games / WEEKS,
        band=band[first[order]],
    )


def weekly(theme: np.ndarray, week: np.ndarray, found: np.ndarray) -> dict[str, dict[int, Any]]:
    """Attempts and miss rate per theme per week, weeks 0 to 7."""
    out: dict[str, dict[int, Any]] = {}
    for t in sorted(set(theme.tolist())):
        out[t] = {}
        for w in range(WEEKS):
            mask = (theme == t) & (week == w)
            n = int(mask.sum())
            if n:
                out[t][w] = {"attempts": n, "miss": round(100 * float((~found[mask]).mean()), 2)}
    return out


def bucket(games_per_week: np.ndarray) -> np.ndarray:
    """The games-per-week bucket label of each player."""
    return np.array(LABELS)[np.searchsorted(EDGES, games_per_week, side="right")]


def noise_floor(p: Players, buckets: bool = True) -> dict[str, dict[str, float]]:
    """Mean, sd and 95th percentile of the absolute change, per bucket and over all."""
    q = p.both()
    d = q.change()
    groups = {"all": np.ones(len(d), bool)}
    if buckets:
        labels = bucket(q.games_per_week)
        groups |= {b: labels == b for b in LABELS}
    out = {}
    for name, mask in groups.items():
        if mask.sum() < 2:
            continue
        x = d[mask]
        out[name] = {
            "players": int(mask.sum()),
            "attempts_per_window": float(np.median(np.minimum(q.n_a, q.n_b)[mask])),
            "mean": round(float(x.mean()), 2),
            "sd": round(float(x.std(ddof=1)), 2),
            "p95_abs": round(float(np.percentile(np.abs(x), 95)), 2),
        }
    return out


def _drop_test(m_a: np.ndarray, n_a: np.ndarray, m_b: np.ndarray, n_b: np.ndarray) -> np.ndarray:
    """One-sided two-proportion z test that B misses less than A, at `ALPHA`."""
    pooled = (m_a + m_b) / (n_a + n_b)
    se = np.sqrt(pooled * (1 - pooled) * (1 / n_a + 1 / n_b))
    z = np.divide(m_a / n_a - m_b / n_b, se, out=np.zeros_like(se, dtype=float), where=se > 0)
    return np.asarray(z > 1.6449, bool)


def power(n_a: int, n_b: int, base: float, effect: float, rng: Rng, sims: int = 4000) -> float:
    """The share of players with these attempts whose test sees a drop of `effect` points."""
    m_a = rng.binomial(n_a, base / 100, sims)
    m_b = rng.binomial(n_b, max(base - effect, 0.0) / 100, sims)
    return float(_drop_test(m_a, np.full(sims, n_a), m_b, np.full(sims, n_b)).mean())


def power_by_bucket(p: Players, base: float, rng: Rng) -> dict[str, dict[str, float]]:
    """Mean power over the players of each bucket, for drops of 5 and 10 points."""
    labels = bucket(p.games_per_week)
    out: dict[str, dict[str, float]] = {}
    for b in LABELS:
        mask = labels == b
        if mask.sum() < 2:
            continue
        pairs = list(zip(p.n_a[mask].tolist(), p.n_b[mask].tolist(), strict=True))
        out[b] = {
            str(e): round(float(np.mean([power(a, c, base, e, rng, 400) for a, c in pairs])), 3)
            for e in (5.0, 10.0)
        }
    return out


def min_attempts(base: float, effect: float, rng: Rng, target: float = 0.8) -> int:
    """The fewest attempts per window for `target` power, up to 2,000."""
    for n in (*range(5, 100, 5), *range(100, 2001, 50)):
        if power(n, n, base, effect, rng) >= target:
            return int(n)
    return 2001


def _estimate(users: np.ndarray, controls: np.ndarray) -> tuple[float, bool]:
    est = float(users.mean() - controls.mean())
    se = float(np.sqrt(users.var(ddof=1) / len(users) + controls.var(ddof=1) / len(controls)))
    return est, se > 0 and abs(est / se) > 1.96


def placebo(p: Players, rng: Rng, rounds: int = 200) -> dict[str, float]:
    """Fake users matched to controls by band and baseline quintile. The truth is zero."""
    q = p.both()
    d = q.change()
    base = q.m_a / q.n_a
    cell = np.char.add(
        q.band.astype(str), np.digitize(base, np.quantile(base, [0.2, 0.4, 0.6, 0.8])).astype(str)
    )
    estimates, hits = [], 0
    for _ in range(rounds):
        fake = rng.random(len(d)) < 0.5
        users, controls = [], []
        for c in np.unique(cell):
            u = np.flatnonzero(fake & (cell == c))
            pool = np.flatnonzero(~fake & (cell == c))
            if len(u) and len(pool):
                users.append(d[u])
                controls.append(d[rng.choice(pool, len(u))])
        est, hit = _estimate(np.concatenate(users), np.concatenate(controls))
        estimates.append(est)
        hits += hit
    return {
        "rounds": rounds,
        "mean_estimate": round(float(np.mean(estimates)), 3),
        "sd_estimate": round(float(np.std(estimates, ddof=1)), 3),
        "false_positive_rate": round(hits / rounds, 3),
    }


def cuped(
    p: Players, effect: float, n_users: Sequence[int], rng: Rng, rounds: int = 500
) -> dict[str, Any]:
    """A drop of `effect` points for half the players, estimated plainly and with CUPED.

    Plain: B miss rate of users minus controls. CUPED (Deng et al., 2013) subtracts
    theta times the centered window A rate, with theta = cov(B, A) / var(A) over everyone.
    """
    q = p.both()
    x, y = 100 * q.m_a / q.n_a, 100 * q.m_b / q.n_b
    theta = float(np.cov(y, x)[0, 1] / np.var(x, ddof=1))
    adjusted = y - theta * (x - x.mean())
    out: dict[str, Any] = {}
    for n in n_users:
        plain, cv = [], []
        for _ in range(rounds):
            users, controls = rng.choice(len(y), n), rng.choice(len(y), n)
            plain.append(y[users].mean() - effect - y[controls].mean())
            cv.append(adjusted[users].mean() - effect - adjusted[controls].mean())
        a, b = np.array(plain), np.array(cv)
        out[str(n)] = {
            "plain_mean": round(float(a.mean()), 3),
            "plain_sd": round(float(a.std(ddof=1)), 3),
            "cuped_mean": round(float(b.mean()), 3),
            "cuped_sd": round(float(b.std(ddof=1)), 3),
            "plain_power": round(float((a < -1.96 * a.std(ddof=1)).mean()), 3),
            "cuped_power": round(float((b < -1.96 * b.std(ddof=1)).mean()), 3),
        }
    return {"theta": round(theta, 3), **out}


def load(attempts_dir: Path) -> dict[str, np.ndarray]:
    """Attempt rows of both months as arrays, with the week from `START`."""
    import duckdb

    files = [str(attempts_dir / m / "shard-*.parquet") for m in MONTHS]
    relation = duckdb.sql(
        f"""
        select player_id, game_id, band, theme, found,
               floor((epoch(played_at) - {START.timestamp()}) / 604800)::int as week
        from read_parquet({files})
        """
    )
    assert relation is not None
    return {k: np.asarray(v) for k, v in relation.fetchnumpy().items()}


def main(argv: Sequence[str] | None = None) -> int:
    """Run the study and write the report. Returns the exit code."""
    from premove_ml.tracking import git_commit, start_run

    p = argparse.ArgumentParser(
        prog="premove_ml.transfer_noise", description=__doc__.split("\n")[0]
    )
    p.add_argument("--attempts-dir", type=Path, default=DATA_DIR / "attempts" / "attempts-v1")
    args = p.parse_args(argv)
    start = time.monotonic()
    rng = np.random.default_rng(SEED)
    rows = load(args.attempts_dir)
    everyone = players(
        rows["player_id"], rows["week"], rows["found"], rows["game_id"], rows["band"]
    )
    both = everyone.both()
    base = float(100 * (both.m_a.sum() + both.m_b.sum()) / (both.n_a.sum() + both.n_b.sum()))
    floor = noise_floor(everyone)
    report: dict[str, Any] = {
        "version": VERSION,
        "months": list(MONTHS),
        "attempts": len(rows["week"]),
        "players_both_windows": len(both.n_a),
        "base_miss": round(base, 2),
        "weekly": weekly(rows["theme"], rows["week"], rows["found"]),
        "noise_floor": floor,
        "power": power_by_bucket(both, base, rng),
        "min_attempts_per_window": {str(e): min_attempts(base, e, rng) for e in (5.0, 10.0)},
        "placebo": placebo(everyone, rng),
        "cuped": cuped(everyone, 5.0, (100, 250, 500, 1000), rng),
        "seed": SEED,
        "commit": git_commit(),
    }
    report["seconds"] = round(time.monotonic() - start, 1)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"transfer-noise-{VERSION}.json"
    path.write_text(json.dumps(report, indent=2) + "\n", "utf-8", newline="\n")
    with start_run("transfer-noise"):
        import mlflow

        mlflow.log_params({"version": VERSION, "seed": SEED, "commit": report["commit"]})
        mlflow.log_metrics(
            {
                "players_both_windows": report["players_both_windows"],
                "base_miss": base,
                "noise_p95_all": floor["all"]["p95_abs"],
                "placebo_fpr": report["placebo"]["false_positive_rate"],
            }
        )
        mlflow.log_artifact(str(path))
    print(json.dumps({k: v for k, v in report.items() if k != "weekly"}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
