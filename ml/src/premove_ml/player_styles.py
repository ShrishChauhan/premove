"""Turn the per-game style table into adjusted style measures, and test that each one repeats.

A raw measure mixes style with rating, colour, time control and opening. This module fits those
effects on the build players' games and keeps what is left. A measure is style only when a
player's own games agree on it: the reliability test splits each player's games into two halves
and correlates them over players.
"""

import hashlib
from dataclasses import dataclass
from pathlib import Path

import duckdb
import numpy as np

SPLITS = ("build", "validation", "test")
MIN_RELIABILITY = 0.5
HALF = 20
"""Games per half in the keep rule, so 40 games per player."""
SEED = 20261221

_TIMED = "nullif(timed, 0)"
_THINK = f"log_think / {_TIMED}"
MEASURES = {
    # Clock
    "pace": _THINK,
    "pace_spread": f"sqrt(greatest(0, log_think_sq / {_TIMED} - ({_THINK}) ** 2))",
    "fast_moves": f"fast / {_TIMED}",
    "longest_think": "longest",
    "clock_low": "clock_low",
    # Sharp or quiet
    "takes": "takes / moves",
    "pawn_moves": "pawn_moves / moves",
    "pawns_far": "pawn_far / nullif(not_endgame, 0)",
    "pieces_far": "piece_far / nullif(piece_moves, 0)",
    "queen_moves": "queen_moves / nullif(not_endgame, 0)",
    "queens_on": "queens_on / moves",
    "pieces_at_20": "pieces_40",
    "uneven_material": "uneven_level / nullif(level_moves, 0)",
    "down_but_fine": "down_but_fine / moves",
    "swing": "swing",
    # King
    "castles": "(castle_ply is not null)::int",
    "castle_ply": "castle_ply",
    "castles_long": "case when castle_ply is not null then castle_long::int end",
    # Pressing or holding
    "length": "ln(moves)",
    "converts": "case when best_w >= 0.75 then score end",
    "saves": "case when worst_w <= 0.25 then score end",
    "quits_early": "case when score = 0 and termination = 'Normal' then last_w end",
    # Phase
    "endgame_gap": "loss_endgame / nullif(n_endgame, 0) - loss_middle / nullif(n_middle, 0)",
    "opening_gap": "loss_opening / nullif(n_opening, 0) - loss_middle / nullif(n_middle, 0)",
}
"""Measure name to SQL over one player-game row. Null means the game says nothing about it."""


@dataclass(frozen=True)
class Games:
    """One row per player per game. `player` indexes `ids`."""

    ids: np.ndarray
    player: np.ndarray
    month: np.ndarray
    elo: np.ndarray
    context: np.ndarray
    opening: np.ndarray
    values: np.ndarray
    names: tuple[str, ...]
    when: np.ndarray
    """Start time in seconds."""


def split_of_player(player_id: str) -> str:
    """Player split v1: 60 build, 20 validation, 20 test, from md5 of the player key."""
    bucket = int(hashlib.md5(f"player:{player_id}".encode()).hexdigest()[:8], 16) % 100
    return SPLITS[0] if bucket < 60 else SPLITS[1] if bucket < 80 else SPLITS[2]


def load(table: Path, min_moves: int = 10) -> Games:
    """Read games with at least `min_moves` moves by the player."""
    select = ", ".join(f"({sql})::double as {name}" for name, sql in MEASURES.items())
    with duckdb.connect() as con:
        con.execute("set preserve_insertion_order = false")
        got = con.execute(
            f"select mover_id, month(played_at) as month, elo::double as elo,"
            " epoch(played_at) as at, (opp_elo - elo)::double as gap, (color = 'w')::int::double as white,"
            " ln(base_s + 40 * inc_s) as clock, (inc_s > 0)::int::double as inc,"
            f" color || ' ' || opening as opening, {select}"
            " from read_parquet($t) where moves >= $m",
            {"t": table.as_posix(), "m": min_moves},
        ).fetchnumpy()

    def column(name: str) -> np.ndarray:
        return np.ma.filled(np.ma.asarray(got[name], float), np.nan)

    ids, player = np.unique(np.asarray(got["mover_id"]).astype(str), return_inverse=True)
    openings = np.unique(np.asarray(got["opening"]).astype(str), return_inverse=True)[1]
    elo, gap, clock = (column(c) for c in ("elo", "gap", "clock"))
    e, g, c = (elo - 1600) / 400, np.clip(gap, -400, 400) / 200, clock - np.log(600)
    context = np.column_stack(
        [np.ones(len(e)), e, e**2, e**3, g, g**2, e * g, column("white"), c, c**2, column("inc")]
    )
    values = np.column_stack([column(n) for n in MEASURES])
    month = column("month").astype(int)
    names = tuple(MEASURES)
    return Games(ids, player, month, elo, context, openings, values, names, column("at"))


def adjust(games: Games, fit: np.ndarray, prior: float = 50.0) -> np.ndarray:
    """Remove context and opening effects from every measure.

    Args:
        games: The game rows.
        fit: True for rows of build players. Only these rows set the effects.
        prior: Games of pull toward zero for each opening's effect.

    Returns:
        Residuals, same shape as `games.values`. Null stays null.
    """
    out = np.full_like(games.values, np.nan)
    size = int(games.opening.max()) + 1
    for j in range(games.values.shape[1]):
        y = games.values[:, j]
        ok = np.isfinite(y)
        use = ok & fit
        beta = np.linalg.lstsq(games.context[use], y[use], rcond=None)[0]
        rest = y - games.context @ beta
        total = np.bincount(games.opening[use], rest[use], size)
        count = np.bincount(games.opening[use], minlength=size)
        out[ok, j] = (rest - (total / (count + prior))[games.opening])[ok]
    return out


def player_means(
    player: np.ndarray, values: np.ndarray, rows: np.ndarray, players: int, min_share: float = 0.1
) -> np.ndarray:
    """Mean of each measure per player over `rows`. Null when too few games speak to it."""
    who, x = player[rows], values[rows]
    games = np.bincount(who, minlength=players)
    out = np.full((players, values.shape[1]), np.nan)
    for j in range(values.shape[1]):
        ok = np.isfinite(x[:, j])
        n = np.bincount(who[ok], minlength=players)
        total = np.bincount(who[ok], x[ok, j], players)
        enough = n >= np.maximum(2, min_share * games)
        out[enough, j] = total[enough] / n[enough]
    return out


def shuffled_rank(player: np.ndarray, seed: int = SEED) -> np.ndarray:
    """Each game's place in a random order of its player's games, from 0."""
    return rank_by(player, np.random.default_rng(seed).random(len(player)))


def rank_by(player: np.ndarray, key: np.ndarray) -> np.ndarray:
    """Each game's place among its player's games when sorted by `key`, from 0."""
    order = np.lexsort((key, player))
    ordered = player[order]
    starts = np.r_[0, np.flatnonzero(np.diff(ordered)) + 1]
    first = np.repeat(starts, np.diff(np.r_[starts, len(player)]))
    rank = np.empty(len(player), int)
    rank[order] = np.arange(len(player)) - first
    return rank


def correlation(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Pearson correlation per column over the rows where both sides have a value."""
    out = np.full(a.shape[1], np.nan)
    for j in range(a.shape[1]):
        ok = np.isfinite(a[:, j]) & np.isfinite(b[:, j])
        if ok.sum() > 2:
            out[j] = np.corrcoef(a[ok, j], b[ok, j])[0, 1]
    return out


def split_half(
    player: np.ndarray, values: np.ndarray, rank: np.ndarray, who: np.ndarray, half: int
) -> tuple[np.ndarray, int]:
    """Correlate two sets of `half` games per player, over the players in `who`.

    Returns:
        The correlation per measure, and the number of players with enough games.
    """
    players = len(who)
    keep = who & (np.bincount(player, minlength=players) >= 2 * half)
    a, b = (
        player_means(player, values, (rank >= lo) & (rank < lo + half), players)[keep]
        for lo in (0, half)
    )
    return correlation(a, b), int(keep.sum())
