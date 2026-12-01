"""The check-in turns: propose a focus, or ask the user to pick one. Pure.

The server computes both turns in one answer. The web moves from `propose` to `ask` when
the user wants other options. Saving the choice gives the confirm turn.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from premove.focus.proposal import ROUND_ORDER, evidence, rank
from premove.focus.templates import (
    ASK,
    LABELS,
    NO_GAMES,
    evidence_text,
    no_pattern_text,
    offer_text,
)
from premove.sessions.types import Focus, MoveRow

type State = Literal["propose", "ask"]
"""The first turn the user sees."""


@dataclass(frozen=True, slots=True)
class Proposal:
    """One ranked focus with its evidence sentence."""

    kind: Focus
    label: str
    misses: int
    evidence: str


@dataclass(frozen=True, slots=True)
class Choice:
    """One focus the user can name, proposed or not."""

    kind: Focus
    label: str


@dataclass(frozen=True, slots=True)
class CheckIn:
    """Both check-in turns.

    Attributes:
        state: `propose` when a kind has enough misses, else `ask`.
        games: The analyzed games the evidence comes from.
        proposals: The ranked kinds, the top one first. Empty in `ask`.
        choices: The four focus kinds, in round order.
        propose_text: The evidence and the offer for the top kind. Empty in `ask`.
        ask_text: The lines of the ask turn.
    """

    state: State
    games: int
    proposals: tuple[Proposal, ...]
    choices: tuple[Choice, ...]
    propose_text: tuple[str, ...]
    ask_text: tuple[str, ...]


def check_in(moves: Sequence[MoveRow], games: int) -> CheckIn:
    """Builds the check-in turns from the user's analyzed moves.

    Args:
        moves: The owner's analyzed moves of the newest analyzed games.
        games: How many analyzed games the moves come from.

    Returns:
        The turns. Every sentence comes from a template.
    """
    proposals = tuple(
        Proposal(
            kind=entry.kind,
            label=LABELS[entry.kind],
            misses=entry.misses,
            evidence=evidence_text(entry.kind, entry.misses, games),
        )
        for entry in rank(evidence(moves))
    )
    choices = tuple(Choice(kind=kind, label=LABELS[kind]) for kind in ROUND_ORDER)
    if proposals:
        top = proposals[0]
        return CheckIn(
            state="propose",
            games=games,
            proposals=proposals,
            choices=choices,
            propose_text=(top.evidence, offer_text(top.kind)),
            ask_text=(ASK,),
        )
    reason = NO_GAMES if games == 0 else no_pattern_text(games)
    return CheckIn(
        state="ask",
        games=games,
        proposals=(),
        choices=choices,
        propose_text=(),
        ask_text=(reason, ASK),
    )
