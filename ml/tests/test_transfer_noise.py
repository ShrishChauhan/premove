"""Tests for the transfer noise study (H2). Synthetic players with known miss rates."""

import numpy as np

from premove_ml.transfer_noise import (
    Players,
    bucket,
    cuped,
    min_attempts,
    noise_floor,
    placebo,
    players,
    power,
    weekly,
    windows,
)


def synthetic(n: int, attempts: int, rate: float, seed: int = 0) -> Players:
    """Players whose true miss rate never changes, with `attempts` per window."""
    rng = np.random.default_rng(seed)
    base = np.clip(rng.normal(rate, 0.1, n), 0.05, 0.95)
    size = np.full(n, attempts)
    return Players(
        n_a=size,
        m_a=rng.binomial(size, base),
        n_b=size,
        m_b=rng.binomial(size, base),
        games_per_week=np.full(n, attempts / 4),
        band=np.where(np.arange(n) % 2 == 0, "low", "high"),
    )


def test_windows_split_eight_weeks() -> None:
    assert windows(np.array([-1, 0, 3, 4, 7, 8])).tolist() == [-1, 0, 0, 1, 1, -1]


def test_players_count_attempts_misses_and_games() -> None:
    p = players(
        player=np.array(["a", "a", "a", "b", "b"]),
        week=np.array([0, 1, 5, 2, 9]),
        found=np.array([True, False, False, True, False]),
        game=np.array(["g1", "g2", "g3", "g4", "g5"]),
        band=np.array(["low", "low", "low", "high", "high"]),
    )
    assert p.n_a.tolist() == [2, 1]
    assert p.m_a.tolist() == [1, 0]
    assert p.n_b.tolist() == [1, 0]
    assert p.m_b.tolist() == [1, 0]
    assert p.games_per_week.tolist() == [3 / 8, 1 / 8]
    assert p.band.tolist() == ["low", "high"]


def test_weekly_rates_per_theme() -> None:
    out = weekly(
        np.array(["fork", "fork", "pin", "fork"]),
        np.array([0, 0, 0, 1]),
        np.array([True, False, False, True]),
    )
    assert out["fork"][0] == {"attempts": 2, "miss": 50.0}
    assert out["fork"][1] == {"attempts": 1, "miss": 0.0}
    assert out["pin"][0] == {"attempts": 1, "miss": 100.0}


def test_bucket_labels() -> None:
    assert bucket(np.array([0.5, 1.0, 2.5, 6.0])).tolist() == ["<1", "1-2", "2-4", "4+"]


def test_noise_floor_shrinks_with_more_attempts() -> None:
    few = noise_floor(synthetic(2000, 5, 0.3), buckets=False)
    many = noise_floor(synthetic(2000, 40, 0.3), buckets=False)
    assert abs(few["all"]["mean"]) < 2.0
    assert many["all"]["p95_abs"] < few["all"]["p95_abs"]


def test_power_is_alpha_with_no_effect_and_high_with_a_big_one() -> None:
    rng = np.random.default_rng(1)
    assert power(20, 20, 30.0, 0.0, rng=rng) < 0.1
    assert power(200, 200, 30.0, 15.0, rng=rng) > 0.95
    assert min_attempts(30.0, 15.0, rng=np.random.default_rng(2)) < min_attempts(
        30.0, 5.0, rng=np.random.default_rng(2)
    )


def test_placebo_finds_no_effect() -> None:
    out = placebo(synthetic(3000, 10, 0.3), rounds=100, rng=np.random.default_rng(3))
    assert abs(out["mean_estimate"]) < 1.0
    assert out["false_positive_rate"] < 0.12


def test_cuped_is_unbiased_and_tighter() -> None:
    p = synthetic(3000, 10, 0.3)
    out = cuped(p, effect=5.0, n_users=(500,), rounds=200, rng=np.random.default_rng(4))
    row = out["500"]
    assert abs(row["plain_mean"] + 5.0) < 1.5
    assert abs(row["cuped_mean"] + 5.0) < 1.5
    assert row["cuped_sd"] < row["plain_sd"]
