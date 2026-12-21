"""Look for groups of players in style space, and test them against data with no groups.

Three checks decide. Prediction strength (Tibshirani and Walther 2005) asks whether two halves of
the players give the same groups. The mixture gain asks whether groups fit new players better
than one cloud. The valley asks whether there is a dip between groups. Each must beat data with
the same skew and correlations but no groups, because such data passes weaker tests (Katahira et
al. 2020).

Archetypes (Cutler and Breiman 1994) are the fallback: extreme styles at the edge of the cloud,
with each player a mix of them.
"""

import numpy as np
from scipy.optimize import linear_sum_assignment
from scipy.stats import gaussian_kde, norm, rankdata
from sklearn.cluster import KMeans
from sklearn.mixture import GaussianMixture

SEED = 20261221


def prediction_strength(a: np.ndarray, b: np.ndarray, k: int, seed: int = SEED) -> float:
    """The worst group's share of player pairs in `b` that the groups of `a` keep together."""
    fit_a = KMeans(k, n_init=5, random_state=seed).fit(a)
    own = KMeans(k, n_init=5, random_state=seed).fit(b).labels_
    other = fit_a.predict(b)
    worst = 1.0
    for g in range(k):
        n = np.bincount(other[own == g], minlength=k).astype(float)
        size = n.sum()
        if size < 2:
            return 0.0
        worst = min(worst, float((n * (n - 1)).sum() / (size * (size - 1))))
    return worst


def copula_null(x: np.ndarray, rows: int, rng: np.random.Generator) -> np.ndarray:
    """Sample rows with the marginals and rank correlations of `x`, and no groups."""
    z = norm.ppf(np.apply_along_axis(rankdata, 0, x) / (len(x) + 1))
    draw = rng.multivariate_normal(np.zeros(x.shape[1]), np.corrcoef(z.T), rows)
    u = norm.cdf(draw)
    return np.column_stack([np.quantile(x[:, j], u[:, j]) for j in range(x.shape[1])])


def mixture_gain(
    train: np.ndarray, held: np.ndarray, ks: list[int], seed: int = SEED
) -> list[float]:
    """Held-out log likelihood per player of a k-group mixture, minus that of one group."""

    def score(k: int) -> float:
        model = GaussianMixture(k, n_init=2, reg_covar=1e-3, random_state=seed)
        return float(model.fit(train).score(held))

    one = score(1)
    return [score(k) - one for k in ks]


def _simplex(v: np.ndarray) -> np.ndarray:
    """Project each row onto weights that are 0 or more and sum to 1."""
    u = -np.sort(-v, axis=1)
    css = np.cumsum(u, axis=1) - 1
    rho = (u - css / np.arange(1, v.shape[1] + 1) > 0).sum(axis=1)
    return np.maximum(v - (css[np.arange(len(v)), rho - 1] / rho)[:, None], 0)


def mix_weights(x: np.ndarray, types: np.ndarray, steps: int = 200) -> np.ndarray:
    """Each player's mix of the archetypes: the convex weights that come closest."""
    gram = types @ types.T
    step = 1 / max(float(np.linalg.eigvalsh(gram)[-1]), 1e-9)
    s = np.full((len(x), len(types)), 1 / len(types))
    target = x @ types.T
    y, t = s, 1.0
    for _ in range(steps):
        new = _simplex(y - step * (y @ gram - target))
        t_new = (1 + np.sqrt(1 + 4 * t * t)) / 2
        y, s, t = new + (t - 1) / t_new * (new - s), new, t_new
    return s


def archetypes(
    x: np.ndarray, k: int, rounds: int = 60, starts: int = 6, seed: int = SEED
) -> np.ndarray:
    """Fit k archetypes. Each is a convex mix of players, so it stays inside the data."""
    rng = np.random.default_rng(seed)
    best, best_error = x[:k], np.inf
    for _ in range(starts):
        chosen = [int(rng.integers(len(x)))]
        while len(chosen) < k:  # start from players far from each other
            gap = np.linalg.norm(x[:, None] - x[chosen][None], axis=2).min(axis=1)
            chosen.append(int(rng.choice(len(x), p=gap**2 / (gap**2).sum())))
        types = x[chosen]
        for _ in range(rounds):
            s = mix_weights(x, types, 30)
            ideal = np.linalg.lstsq(s, x, rcond=None)[0]
            types = mix_weights(ideal, x, 60) @ x if len(x) <= 400 else _inside(ideal, x)
        error = float(((x - mix_weights(x, types) @ types) ** 2).sum())
        if error < best_error:
            best, best_error = types, error
    return best


def _inside(ideal: np.ndarray, x: np.ndarray, near: int = 200) -> np.ndarray:
    """Pull each ideal point back to the closest mix of its `near` most extreme players."""
    out = np.empty_like(ideal)
    centre = x.mean(axis=0)
    for i, point in enumerate(ideal):
        edge = np.argsort(-((x - centre) @ (point - centre)))[:near]
        out[i] = mix_weights(point[None], x[edge], 60)[0] @ x[edge]
    return out


def valley(x: np.ndarray, k: int, seed: int = SEED) -> float:
    """Mean dip between each group and its nearest neighbour: 1 means none, 0 means empty space.

    The players of both groups are projected on the line through the two centres. The dip is the
    lowest density between the centres over the lower of the two densities near them.
    """
    fit = KMeans(k, n_init=5, random_state=seed).fit(x)
    centres = fit.cluster_centers_
    gaps = np.linalg.norm(centres[:, None] - centres[None], axis=2)
    np.fill_diagonal(gaps, np.inf)
    dips = []
    for g, other in enumerate(gaps.argmin(axis=1)):
        line = centres[other] - centres[g]
        pair = x[(fit.labels_ == g) | (fit.labels_ == other)]
        t = (pair - centres[g]) @ line / (line @ line)
        density = gaussian_kde(t)(np.linspace(-0.25, 1.25, 31))
        peaks = density[:11].max(), density[20:].max()  # up to 0.25 past each centre
        dips.append(min(1.0, float(density[10:21].min() / min(peaks))))
    return float(np.mean(dips))


def match(a: np.ndarray, b: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Pair the rows of `a` and `b` by correlation. Returns the order of `b` and each pair's r."""
    r = np.atleast_2d(np.corrcoef(a, b))[: len(a), len(a) :]
    rows, cols = linear_sum_assignment(-r)
    return cols, r[rows, cols]


def explained(x: np.ndarray, types: np.ndarray) -> float:
    """Share of the variance that the mixes explain."""
    rest = x - mix_weights(x, types) @ types
    return float(1 - (rest**2).sum() / ((x - x.mean(axis=0)) ** 2).sum())
