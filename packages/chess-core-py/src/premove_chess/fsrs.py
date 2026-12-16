"""FSRS-6 memory rule, shared by the H1b replay and the G9 re-test schedule.

Written by hand from the open-spaced-repetition wiki ("The Algorithm",
github.com/open-spaced-repetition/awesome-fsrs/wiki/The-Algorithm), with its default weights:
- Recall R = (1 + factor t / S) ^ -w20, with factor = 0.9 ^ (-1 / w20) - 1, so R(S) = 0.9.
- First attempt: S0 = w[G - 1]. D0(G) = w4 - e ^ (w5 (G - 1)) + 1, clipped to 1 to 10.
- Difficulty: D' = D - w6 (G - 3) (10 - D) / 9, then mean reversion w7 D0(4) + (1 - w7) D'.
- Pass: S' = S (e ^ w8 (11 - D) S ^ -w9 (e ^ (w10 (1 - R)) - 1) b + 1). b is w15 for Hard,
  w16 for Easy, else 1.
- Lapse: S' = w11 D ^ -w12 ((S + 1) ^ w13 - 1) e ^ (w14 (1 - R)), capped at S / e ^ (w17 w18).
- Same day (under 1 day): S' = S e ^ (w17 (G - 3 + w18)) S ^ -w19, never below S on a pass.

Pure: no numpy, so the API can import it.
"""

import math
from collections.abc import Sequence

AGAIN, HARD, GOOD, EASY = 1, 2, 3, 4
"""FSRS grades."""

DEFAULT_WEIGHTS: tuple[float, ...] = (
    0.212, 1.2931, 2.3065, 8.2956, 6.4133, 0.8334, 3.0194, 0.001, 1.8722, 0.1666, 0.796,
    1.4835, 0.0614, 0.2629, 1.6483, 0.6014, 1.8729, 0.5425, 0.0912, 0.0658, 0.1542,
)  # fmt: skip
"""FSRS-6 default weights w0 to w20 from the wiki."""

S_MIN = 0.001
"""The smallest stability, in days."""


def retrievability(t: float, s: float, w: Sequence[float] = DEFAULT_WEIGHTS) -> float:
    """Chance to recall after `t` days at stability `s`."""
    factor = 0.9 ** (-1 / w[20]) - 1
    return float((1 + factor * t / s) ** -w[20])


def _d0(grade: int, w: Sequence[float]) -> float:
    return min(max(w[4] - math.exp(w[5] * (grade - 1)) + 1, 1.0), 10.0)


def first_state(grade: int, w: Sequence[float] = DEFAULT_WEIGHTS) -> tuple[float, float]:
    """Stability and difficulty after the first attempt."""
    return w[grade - 1], _d0(grade, w)


def review(
    s: float, d: float, t: float, grade: int, w: Sequence[float] = DEFAULT_WEIGHTS
) -> tuple[float, float]:
    """Stability and difficulty after a review `t` days after the last one."""
    r = retrievability(t, s, w)
    if t < 1:
        growth = math.exp(w[17] * (grade - 3 + w[18])) * s ** -w[19]
        new_s = s * (max(growth, 1.0) if grade >= GOOD else growth)
    elif grade >= HARD:
        bonus = w[15] if grade == HARD else w[16] if grade == EASY else 1.0
        growth = math.exp(w[8]) * (11 - d) * s ** -w[9] * (math.exp(w[10] * (1 - r)) - 1)
        new_s = s * (growth * bonus + 1)
    else:
        lapse = w[11] * d ** -w[12] * ((s + 1) ** w[13] - 1) * math.exp(w[14] * (1 - r))
        new_s = min(lapse, s / math.exp(w[17] * w[18]))
    damped = d - w[6] * (grade - 3) * (10 - d) / 9
    new_d = w[7] * _d0(4, w) + (1 - w[7]) * damped
    return max(new_s, S_MIN), min(max(new_d, 1.0), 10.0)


def interval_days(s: float, max_days: int) -> int:
    """Whole days until recall falls to 90%, which is `s` days. At least 1, at most `max_days`."""
    return min(max(round(s), 1), max_days)
