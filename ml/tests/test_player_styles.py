import numpy as np
import pytest

from premove_ml.player_clusters import (
    archetypes,
    copula_null,
    explained,
    match,
    mix_weights,
    mixture_gain,
    prediction_strength,
    valley,
)
from premove_ml.player_styles import (
    Games,
    adjust,
    player_means,
    shuffled_rank,
    split_half,
    split_of_player,
)

RNG = np.random.default_rng(7)


def _games(players: int, each: int, style_sd: float) -> tuple[Games, np.ndarray]:
    """Fake games: value = style + 2 x context + opening effect + noise."""
    player = np.repeat(np.arange(players), each)
    n = len(player)
    style = RNG.normal(0, style_sd, players)
    context = np.column_stack([np.ones(n), RNG.normal(size=n)])
    opening = RNG.integers(0, 3, n)
    y = style[player] + 2 * context[:, 1] + np.array([-3, 0, 3])[opening] + RNG.normal(size=n)
    ids = np.array([str(i) for i in range(players)])
    zero = np.zeros(n)
    return Games(ids, player, zero, zero, context, opening, y[:, None], ("m",), zero), style


def test_adjust_removes_context_and_opening_but_keeps_style() -> None:
    games, style = _games(300, 40, 1.0)
    rest = adjust(games, np.ones(len(games.player), bool))
    means = player_means(games.player, rest, np.ones(len(rest), bool), 300)[:, 0]
    assert np.corrcoef(means, style)[0, 1] > 0.97
    assert abs(np.corrcoef(rest[:, 0], games.context[:, 1])[0, 1]) < 0.02


def test_adjust_learns_from_the_fit_rows_only() -> None:
    games, _ = _games(50, 20, 1.0)
    fit = games.player < 25
    first = adjust(games, fit)
    games.values[~fit] += 100
    np.testing.assert_allclose(adjust(games, fit)[fit], first[fit])


def test_split_half_matches_theory_and_is_zero_without_style() -> None:
    # Style sd 0.5, noise sd 1, 20 games: r = 0.25 / (0.25 + 1 / 20) = 0.83.
    for sd, expected in ((0.5, 0.83), (0.0, 0.0)):
        games, _ = _games(1500, 40, sd)
        rest = adjust(games, np.ones(len(games.player), bool))
        rank = shuffled_rank(games.player)
        r, n = split_half(games.player, rest, rank, np.ones(1500, bool), 20)
        assert n == 1500
        assert r[0] == pytest.approx(expected, abs=0.07)


def test_player_means_need_enough_games() -> None:
    values = np.array([[1.0], [3.0], [np.nan], [5.0], [np.nan]])
    out = player_means(np.array([0, 0, 0, 1, 1]), values, np.ones(5, bool), 2)
    assert out[0, 0] == 2.0
    assert np.isnan(out[1, 0])


def test_player_split_is_fixed_and_near_60_20_20() -> None:
    got = [split_of_player(f"p{i}") for i in range(5000)]
    assert got.count("build") / 5000 == pytest.approx(0.6, abs=0.03)
    assert got.count("test") / 5000 == pytest.approx(0.2, abs=0.03)


def test_real_groups_pass_both_checks() -> None:
    centres = np.array([[0, 0], [7, 0], [0, 7]])
    x = centres[RNG.integers(0, 3, 1800)] + RNG.normal(size=(1800, 2))
    a, b = x[:900], x[900:]
    assert prediction_strength(a, b, 3) > 0.95
    assert valley(a, 3) < 0.2
    nulls = [
        mixture_gain(copula_null(a, 900, RNG), copula_null(a, 900, RNG), [3]) for _ in range(5)
    ]
    assert mixture_gain(a, b, [3])[0] > max(n[0] for n in nulls)


def test_a_skewed_cloud_without_groups_fails() -> None:
    z = RNG.multivariate_normal([0, 0], [[1, 0.5], [0.5, 1]], 3000)
    x = np.exp(0.7 * z)
    a, b = x[:1500], x[1500:]
    gain = mixture_gain(a, b, [3])[0]
    assert gain > 0.1  # a mixture beats one Gaussian on skew alone
    nulls = [
        mixture_gain(copula_null(a, 1500, RNG), copula_null(a, 1500, RNG), [3])[0] for _ in range(8)
    ]
    assert min(nulls) - 0.1 < gain < max(nulls) + 0.1
    assert prediction_strength(a, b, 6) < 0.8
    assert valley(RNG.normal(size=(3000, 3)), 4) > 0.9


def test_archetypes_find_the_corners_of_a_triangle() -> None:
    corners = np.array([[0.0, 0.0, 1.0], [6.0, 0.0, 0.0], [0.0, 6.0, 0.0]])
    x = RNG.dirichlet([0.6] * 3, 600) @ corners
    found = archetypes(x, 3, starts=2)
    order, r = match(corners, found)
    assert r.min() > 0.95
    assert np.abs(found[order] - corners).max() < 0.9
    assert explained(x, found) > 0.97
    weights = mix_weights(x, found)
    np.testing.assert_allclose(weights.sum(axis=1), 1, atol=1e-6)
    assert weights.min() >= 0
