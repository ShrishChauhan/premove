"""Fixed check-in text. Every sentence fills counts from stored engine facts. No LLM."""

from datetime import date

from premove.focus.receipt import Moment
from premove.sessions.types import Focus

LABELS: dict[Focus, str] = {
    "conversion": "Convert winning positions",
    "better_move": "Find forcing moves",
    "which_blunder": "Spot blunders before you play",
    "anything_here": "Find quiet moves",
}
"""The name of each focus, as the user sees it."""

_OFFERS: dict[Focus, str] = {
    "conversion": "Train conversion for 7 days?",
    "better_move": "Train forcing moves for 7 days?",
    "which_blunder": "Train blunder checks for 7 days?",
    "anything_here": "Train quiet moves for 7 days?",
}

ASK = "Pick one for the next 7 days."
NO_GAMES = "Analyze a few games first."


def evidence_text(kind: Focus, n: int, games: int) -> str:
    """One factual sentence: how often the kind's miss happened in the user's games."""
    start = "In your last game" if games == 1 else f"In your last {games} games"
    match kind:
        case "conversion":
            positions = "position" if n == 1 else "positions"
            return f"{start}, {n} winning or drawn {positions} slipped away."
        case "better_move":
            return f"{start}, a check, capture or promotion was better than your move {_times(n)}."
        case "which_blunder":
            if n == 1:
                return f"{start}, 1 of your moves was a blunder."
            return f"{start}, {n} of your moves were blunders."
        case "anything_here":
            return f"{start}, a quiet move was best and you missed it {_times(n)}."


def offer_text(kind: Focus) -> str:
    """The question that offers the focus for 7 days."""
    return _OFFERS[kind]


def confirm_text(kind: Focus, ends_on: date) -> str:
    """The line after the user agrees. It names the last day of the focus."""
    # `%-d` fails on Windows, so the day comes from `d.day`.
    return f"Focus set: {LABELS[kind]}, until {ends_on:%a} {ends_on:%b} {ends_on.day}."


def no_pattern_text(games: int) -> str:
    """The line when no kind has enough misses to propose."""
    window = "your last game" if games == 1 else f"your last {games} games"
    return f"No clear pattern in {window}."


def receipt_text(found: Moment) -> str:
    """The receipt line: the move, the loose piece and whether the cue held."""
    start = f"Move {found.move_number}."
    if found.outcome == "held":
        took = f", took a free {found.took}" if found.took else ""
        return (
            f"{start} Your {found.piece} on {found.square} was under attack."
            f" You played {found.san}{took} and left no piece loose."
        )
    return f"{start} After {found.san}, your {found.piece} on {found.square} was loose."


def sample_text(games: int, came_up: int, held: int) -> str:
    """The sample beside the receipt: every moment in the games read."""
    window = "your last game" if games == 1 else f"your last {games} games"
    return f"In {window}, it came up {_times(came_up)}. Held: {held} of {came_up}."


def _times(n: int) -> str:
    return "once" if n == 1 else f"{n} times"
