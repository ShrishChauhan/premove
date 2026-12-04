"""Chess.com ratings on the Lichess scale. Only the planner's rating estimate reads them.

The pairs come from `chesscom_ratings.json`, a copy of the ChessGoals rating comparison.
Both of its tables key on Chess.com blitz. Joining them on that column pairs Chess.com bullet,
blitz and rapid with Lichess bullet, blitz and rapid. Daily games use the rapid pairs, since
the source has no daily column.
"""

import json
from bisect import bisect_right
from functools import cache
from importlib.resources import files
from typing import Literal

type TimeClass = Literal["bullet", "blitz", "rapid"]

TIME_CLASSES: tuple[TimeClass, ...] = ("bullet", "blitz", "rapid")
"""The Chess.com time classes the source covers."""

# Speed as stored for a Chess.com game. Daily is stored as `correspondence`.
_SPEED_CLASS: dict[str, TimeClass] = {
    "bullet": "bullet",
    "blitz": "blitz",
    "rapid": "rapid",
    "correspondence": "rapid",
}


@cache
def pairs(time_class: TimeClass) -> tuple[tuple[int, int], ...]:
    """The published (Chess.com, Lichess) pairs of one time class, by Chess.com rating.

    Args:
        time_class: `bullet`, `blitz` or `rapid`.

    Returns:
        The pairs, lowest Chess.com rating first.
    """
    raw = json.loads(
        files("premove.sessions").joinpath("chesscom_ratings.json").read_text(encoding="utf-8")
    )
    chesscom = {row[0]: row for row in raw["chesscom"]["rows"]}
    lichess = {row[0]: row for row in raw["lichess"]["rows"]}
    cc_column = raw["chesscom"]["columns"].index(f"chesscom_{time_class}")
    li_column = raw["lichess"]["columns"].index(f"lichess_{time_class}")
    return tuple(
        sorted(
            (chesscom[key][cc_column], lichess[key][li_column])
            for key in chesscom.keys() & lichess.keys()
        )
    )


def lichess_scale(provider: str, speed: str, rating: int) -> int:
    """A game rating on the Lichess scale of its speed.

    Between two published rows the value interpolates linearly. Past either end of the
    table it shifts by that end row's offset.

    Args:
        provider: `lichess` or `chesscom`.
        speed: The stored game speed.
        rating: The rating on the provider's own scale.

    Returns:
        The Lichess-scale rating. Lichess ratings come back unchanged.

    Raises:
        ValueError: An unknown provider, or a Chess.com speed the source does not cover.
    """
    if provider == "lichess":
        return rating
    if provider != "chesscom":
        raise ValueError(f"Unknown provider {provider}")
    time_class = _SPEED_CLASS.get(speed)
    if time_class is None:
        raise ValueError(f"No Chess.com rating map for speed {speed}")
    points = pairs(time_class)
    index = bisect_right(points, rating, key=lambda point: point[0])
    if index == 0:
        x, y = points[0]
        return rating + y - x
    if index == len(points):
        x, y = points[-1]
        return rating + y - x
    (x0, y0), (x1, y1) = points[index - 1], points[index]
    return round(y0 + (rating - x0) * (y1 - y0) / (x1 - x0))
