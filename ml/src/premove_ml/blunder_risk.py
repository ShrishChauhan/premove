"""Blunder risk (E6): logistic baselines, metrics and the paired bootstrap.

The probability that the mover blunders in a position, given rating and clock. The labels come
from `premove_ml.blunder_labels`.
"""

from dataclasses import dataclass
from typing import Any

import numpy as np
import numpy.typing as npt

EPS = 1e-7
"""Probabilities are clipped to [EPS, 1 - EPS] before the log loss."""


def _sigmoid(z: npt.NDArray[np.float64]) -> npt.NDArray[np.float64]:
    return np.asarray(1 / (1 + np.exp(-np.clip(z, -30, 30))), dtype=np.float64)


@dataclass(frozen=True)
class LogisticModel:
    """Logistic regression on standardized columns."""

    mean: tuple[float, ...]
    scale: tuple[float, ...]
    weights: tuple[float, ...]
    """Per standardized column."""
    bias: float

    def predict(self, x: npt.NDArray[Any]) -> npt.NDArray[np.float64]:
        """Blunder probability per row."""
        z = (np.asarray(x, dtype=np.float64) - self.mean) / self.scale
        return _sigmoid(z @ np.array(self.weights) + self.bias)

    def coef(self) -> tuple[list[float], float]:
        """Weights and bias in the original column units."""
        w = np.array(self.weights) / np.array(self.scale)
        return w.tolist(), float(self.bias - np.sum(w * np.array(self.mean)))

    def to_json(self) -> dict[str, Any]:
        """Plain numbers, for `logistic.json`."""
        return {"mean": self.mean, "scale": self.scale, "weights": self.weights, "bias": self.bias}

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "LogisticModel":
        """The inverse of `to_json`."""
        return cls(tuple(data["mean"]), tuple(data["scale"]), tuple(data["weights"]), data["bias"])


def fit_logistic(
    x: npt.NDArray[Any], y: npt.NDArray[Any], l2: float = 1e-4, steps: int = 50
) -> LogisticModel:
    """Fit by Newton steps (IRLS). Deterministic: no random start, no sampling.

    Args:
        x: Rows by columns. Each column is standardized first.
        y: 0 or 1 per row.
        l2: Ridge penalty on the weights per row, not on the bias. It keeps a step finite
            when a column separates the classes.
        steps: Upper limit. The fit stops when no coefficient moves more than 1e-10.
    """
    x = np.asarray(x, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    mean, scale = x.mean(axis=0), x.std(axis=0)
    scale = np.where(scale > 0, scale, 1.0)
    design = np.column_stack([(x - mean) / scale, np.ones(len(y))])
    n, k = design.shape
    penalty = np.diag([l2 * n] * (k - 1) + [0.0])
    beta = np.zeros(k)
    for _ in range(steps):
        p = _sigmoid(design @ beta)
        grad = design.T @ (p - y) + penalty @ beta
        hess = design.T @ (design * (p * (1 - p))[:, None]) + penalty
        step = np.linalg.solve(hess, grad)
        beta -= step
        if np.max(np.abs(step)) < 1e-10:
            break
    return LogisticModel(
        tuple(mean.tolist()), tuple(scale.tolist()), tuple(beta[:-1].tolist()), float(beta[-1])
    )


def auc(y: npt.NDArray[Any], score: npt.NDArray[Any]) -> float:
    """Area under the ROC curve from average ranks, so ties count half. NaN with one class."""
    y = np.asarray(y).astype(bool)
    pos = int(y.sum())
    neg = len(y) - pos
    if pos == 0 or neg == 0:
        return float("nan")
    _, inverse, counts = np.unique(score, return_inverse=True, return_counts=True)
    ends = np.cumsum(counts)
    ranks = (ends - (counts - 1) / 2)[inverse]
    return float((ranks[y].sum() - pos * (pos + 1) / 2) / (pos * neg))


def log_loss(y: npt.NDArray[Any], p: npt.NDArray[Any]) -> float:
    """Mean binary cross-entropy, with p clipped to [EPS, 1 - EPS]."""
    y = np.asarray(y, dtype=np.float64)
    p = np.clip(np.asarray(p, dtype=np.float64), EPS, 1 - EPS)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def top_rate(
    y: npt.NDArray[Any], score: npt.NDArray[Any], share: float = 0.1
) -> tuple[float, float]:
    """Blunder rate among the top `share` of rows by score, and its lift over the base rate.

    Lift is the product number (Cowork change 3): flagged positions are N times likelier
    to be blunders. Ties at the cut follow a stable sort of the row order.
    """
    y = np.asarray(y, dtype=np.float64)
    n = max(1, round(len(y) * share))
    order = np.argsort(-np.asarray(score, dtype=np.float64), kind="stable")[:n]
    rate = float(y[order].mean())
    base = float(y.mean())
    return rate, (rate / base if base > 0 else float("nan"))


def paired_bootstrap_auc(
    y: npt.NDArray[Any],
    score_a: npt.NDArray[Any],
    score_b: npt.NDArray[Any],
    resamples: int = 1000,
    seed: int = 0,
) -> tuple[float, float, float]:
    """AUC(a) - AUC(b) and its 95% percentile interval (Cowork change 2).

    Each resample draws the same rows for both methods, so the interval is for the gap.
    A resample with one class only is skipped.

    Returns:
        The difference on all rows, then the 2.5% and 97.5% percentiles.
    """
    y = np.asarray(y)
    rng = np.random.default_rng(seed)
    diffs = []
    for _ in range(resamples):
        idx = rng.integers(0, len(y), len(y))
        d = auc(y[idx], score_a[idx]) - auc(y[idx], score_b[idx])
        if not np.isnan(d):
            diffs.append(d)
    low, high = np.percentile(diffs, [2.5, 97.5])
    return auc(y, score_a) - auc(y, score_b), float(low), float(high)
