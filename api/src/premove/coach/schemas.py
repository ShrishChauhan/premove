"""Request and answer bodies of the coach gateway."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from premove_chess import Cp, Eval, Mate

MAX_PV_PLIES = 12
"""The longest engine line the browser may send. The facts read only the first few plies."""
MAX_CP = 32_000
"""Stockfish never reports a centipawn eval past this."""
MAX_MATE = 128
"""The longest mate distance the browser may send, in moves."""

MAX_PROBES = 40
"""The most probe results one request may carry. A full position gives about 25 (G2c)."""
MAX_POSITIONS = 6
"""Extra searched positions: two null-move positions and the positions after their threats."""
MAX_FORBIDS = 2
"""Forbid probes: the position after the move without its best reply (G2e2)."""

_UCI = r"^[a-h][1-8][a-h][1-8][qrbn]?$"
type Uci = Annotated[str, StringConstraints(pattern=_UCI)]
type SquareName = Annotated[str, StringConstraints(pattern=r"^[a-h][1-8]$")]
_PROBE_SQUARES = {"key": 1, "pair": 2, "null": 0}


class CoachEngineLine(BaseModel):
    """The browser engine's answer for one position: the best eval and the best line.

    The eval is from White's view: `cp` in centipawns or `mate` in moves, never both. A
    negative `mate` means Black mates.
    """

    model_config = ConfigDict(extra="forbid")

    cp: int | None = Field(default=None, ge=-MAX_CP, le=MAX_CP)
    mate: int | None = Field(default=None, ge=-MAX_MATE, le=MAX_MATE)
    pv: list[Uci] = Field(max_length=MAX_PV_PLIES)

    @model_validator(mode="after")
    def _one_eval(self) -> "CoachEngineLine":
        if (self.cp is None) == (self.mate is None):
            raise ValueError("send cp or mate, not both")
        if self.mate == 0:
            raise ValueError("mate must not be 0")
        return self

    @property
    def value(self) -> Eval:
        """The eval as `premove_chess` types it."""
        return Mate(self.mate) if self.mate is not None else Cp(self.cp or 0)


class CoachProbe(BaseModel):
    """One browser probe result (G2c): a piece removed, two removed, or the move passed.

    The eval is from White's view, as in `CoachEngineLine`. Neither `cp` nor `mate` when the
    probe position has no legal move. `effect` is the owner's loss in win chance, in points.
    """

    model_config = ConfigDict(extra="forbid")

    kind: Literal["key", "pair", "null"]
    squares: list[SquareName] = Field(max_length=2)
    cp: int | None = Field(default=None, ge=-MAX_CP, le=MAX_CP)
    mate: int | None = Field(default=None, ge=-MAX_MATE, le=MAX_MATE)
    effect: float | None = Field(default=None, ge=-100, le=100)

    @model_validator(mode="after")
    def _shape(self) -> "CoachProbe":
        if len(set(self.squares)) != _PROBE_SQUARES[self.kind] or len(self.squares) != len(
            set(self.squares)
        ):
            raise ValueError("key probes name 1 square, pairs 2 different ones, null none")
        if self.cp is not None and self.mate is not None:
            raise ValueError("send cp or mate, not both")
        if self.mate == 0:
            raise ValueError("mate must not be 0")
        return self

    @property
    def value(self) -> Eval | None:
        """The eval as `premove_chess` types it, or None."""
        if self.mate is not None:
            return Mate(self.mate)
        return None if self.cp is None else Cp(self.cp)


class CoachPosition(CoachEngineLine):
    """One more position the browser searched for the coach's probes (G2e3a)."""

    fen: str = Field(max_length=100, description="The searched position.")


class CoachForbid(CoachPosition):
    """A forbid probe: the search of `fen` with `move` left out (G2e2)."""

    move: Uci = Field(description="The move the search may not play.")


class ExplainRequest(BaseModel):
    """One move to explain, with the browser engine's output before and after it."""

    model_config = ConfigDict(extra="forbid")

    fen: str = Field(max_length=100, description="The position before the move.")
    move_uci: Uci = Field(description="The played move.")
    before: CoachEngineLine = Field(
        description="Best eval and line of the position before the move."
    )
    after: CoachEngineLine = Field(description="Best eval and line of the position after the move.")
    probes: list[CoachProbe] = Field(
        default_factory=list,
        max_length=MAX_PROBES,
        description="Browser probe results for the position before the move (G2c).",
    )
    positions: list[CoachPosition] = Field(
        default_factory=list,
        max_length=MAX_POSITIONS,
        description="Null-move and threat positions, searched for threat and prevention facts.",
    )
    forbids: list[CoachForbid] = Field(
        default_factory=list,
        max_length=MAX_FORBIDS,
        description="Forbid probes, searched for refutation facts.",
    )


class CoachFact(BaseModel):
    """One engine fact the answer may cite."""

    id: str
    kind: str
    text: str


class CoachSentence(BaseModel):
    """One sentence of the answer and the ids of the facts it cites."""

    text: str
    fact_ids: list[str]


class ExplainAnswer(BaseModel):
    """The coach's answer.

    `source` says where the sentences come from: the LLM, the cache of an earlier LLM answer,
    or the template (the facts as they are). `reason` says why the template answered: the LLM
    is off, a budget is spent, the provider failed, or the claim check dropped every sentence.
    """

    sentences: list[CoachSentence]
    facts: list[CoachFact]
    source: Literal["llm", "cache", "template"]
    reason: Literal["off", "budget", "provider", "check"] | None = None
