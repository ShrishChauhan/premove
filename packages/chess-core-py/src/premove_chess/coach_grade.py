"""The wording of a move's grade and of the best move (c27).

A plain grade is wrong most often when the drop sits near a class border, and a plain cost when the
two depths differ. So the coach says less there: "at least a mistake", "at least 10 points". On 800
fresh pairs 6 of 1,294 statements were wrong at two depths (0.46%), against 7.38% for the old
wording. One depth alone missed the 1% bar (1.09% at 300k nodes).
"""

from collections.abc import Sequence

from premove_chess import BLUNDER_DROP, INACCURACY_DROP, MISTAKE_DROP

BEST_GAP = 2.0
"""The best move must beat the second best by this many points before the coach names it."""
LOW_MARGIN = 1.0
"""A drop this close above a class border states the milder class as a floor."""
HIGH_MARGIN = 2.0
"""A drop this close below the next border states its own class as a floor."""
COST_MARGIN = 4.0
"""The stated cost sits at least this far under the lower drop."""
COST_STEP = 5
"""A stated cost is a multiple of this."""
_CUTS = (INACCURACY_DROP, MISTAKE_DROP, BLUNDER_DROP)
_NAMES = ("a good move", "an inaccuracy", "a mistake", "a blunder")


def _level(drop: float) -> int:
    return sum(drop >= cut for cut in _CUTS)


def grade_text(san: str, side: str, drops: Sequence[float]) -> str | None:
    """The grade sentence, or None when the depths give different classes.

    Args:
        san: The played move.
        side: "White" or "Black", the side that played it.
        drops: The move's drop in win chance at each depth.
    """
    levels = {_level(d) for d in drops}
    if len(levels) != 1:
        return None
    level = levels.pop()
    if level == 0:
        return f"{san} is {_NAMES[0]}."
    bound = ""
    if min(drops) - _CUTS[level - 1] < LOW_MARGIN:
        level -= 1
        if level == 0:
            return f"{san} is at worst {_NAMES[1]}."
        bound = "at least "
    elif level < len(_CUTS) and max(drops) >= _CUTS[level] - HIGH_MARGIN:
        bound = "at least "
    said = f"{san} is {bound}{_NAMES[level]}."
    floor = COST_STEP * int((min(drops) - COST_MARGIN) // COST_STEP)
    if floor < COST_STEP:
        return said
    return f"{said} It costs {side} at least {floor} points of win chance."
