"""Request and response bodies of the session routes."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from premove.sessions.types import Role, Source
from premove_chess.slide_ideas import SlideIdea

type StoredKind = Literal["better_move", "which_blunder", "anything_here", "conversion", "puzzle"]
"""The kinds an item row can hold. The close item shows its stored kind."""

type TodayStatus = Literal["scheduled", "started", "completed", "missed", "empty"]
"""A stored session status, or `empty` when the user has nothing to train yet."""

type PunishArm = Literal["predict", "show"]
"""Design row D3: predict asks for the punishment before the refutation, show does not."""

type GhostArm = Literal["ghost", "none"]
"""Design row D11: ghost shows the game move after a correct answer, none does not."""

type EndArm = Literal["card", "plain"]
"""Design row D18: card shows the knight hop and tomorrow's position, plain does not."""

type EndRating = Literal["good", "fine", "hard"]
"""The one-tap end rating of a session (design row D18b)."""

type HowSureArm = Literal["sure", "plain"]
"""Design row D20: sure asks "Play, sure" or "Play, guessing" before a first try."""

type Confidence = Literal["sure", "guess"]
"""How sure the user was of the first try of an item (D20)."""

type WorkedSent = Literal["watched", "known"]
"""D23: the user watched the worked example, or tapped "I know this one" and played it."""

type WhyArm = Literal["on", "off"]
"""Row G4: on asks what the best move does before the first try, off does not."""

type WhySent = Literal["right", "wrong", "unpicked"]
"""Row G4: the pick in the on arm. `unpicked` marks an off-arm item that had a check."""

type HintArm = Literal["human", "engine"]
"""Row G12: human may point the hint at a move Maia-2 proposes, engine keeps the solution."""

type HintFallback = Literal["off", "no-model", "gate", "no-rating", "slow", "failed", "none"]
"""Row G12: why the human arm showed the engine hint, in the browser's check order."""

type PlayArm = Literal["play", "control"]
"""Row G16: play offers the play-it-out step after a slide item, control does not."""

type PlayOutcome = Literal[
    "off", "no-model", "gate", "no-rating", "skipped", "control", "declined", "failed", "done"
]
"""Row G16: how the step went. The first six are the browser's checks, in order."""


class PlayOut(BaseModel):
    """Row G16: the slide item's play-it-out arm and the user's rounded rating."""

    arm: PlayArm
    # The route fills it, so cached entries get a fresh rating.
    elo: int | None = None


class GhostMove(BaseModel):
    """The move the user played in the game at this position, and when (D11)."""

    uci: str
    played_at: datetime


class RuleQuote(BaseModel):
    """The user's own rule for one of the item's cards, quoted back after the item (D17)."""

    concept_key: str
    text: str
    saved_at: datetime


class NameQuiz(BaseModel):
    """Design row D21: "Which idea was it?" after a correct answer, name arm only."""

    # The asked card, then the three chips in display order. The answer is one of them.
    answer: str
    choices: list[str]
    # What the detector found, then what each wrong chip needs.
    tell: str


class NameBody(BaseModel):
    """Body of `POST /sessions/{session_id}/name`: the chip the user picked (D21)."""

    item_id: UUID
    picked: str = Field(max_length=64)


class NameResult(BaseModel):
    """Answer of `POST /sessions/{session_id}/name`: whether the pick named the asked card."""

    right: bool
    concept_key: str


class WorkedExample(BaseModel):
    """Design row D23: the coach plays this item first, example arm only."""

    concept_key: str
    # What the detector found, the same sentence D21 uses. The last step says it.
    idea: str


class TodayItem(BaseModel):
    """One item of today's session, in play order."""

    item_id: UUID
    # The close item has role `close`. That marks it as a review of a solved item.
    role: Role
    kind: StoredKind
    source: Source
    epd: str
    solution_uci: list[str]
    themes: list[str]
    # The puzzle rating. None for own-game items.
    rating: int | None
    # Concept card keys from `concepts_for`, in library order. The default keeps entries
    # cached before cards existed valid.
    concepts: list[str] = []
    # The D3 arm, own-game items only. The route fills it, so cached entries get it too.
    punish_arm: PunishArm | None = None
    # The D11 game move, own-game items in the ghost arm only. The route clears the none arm.
    ghost: GhostMove | None = None
    # D17: the practised card to ask a rule for, prompt arm only, and a saved rule to quote.
    # The route fills both, so cached entries get fresh values.
    rule_ask: str | None = None
    rule_quote: RuleQuote | None = None
    # D21: the naming quiz, name arm inside the trial only. The route fills it.
    name_quiz: NameQuiz | None = None
    # D23: the worked example of a card new to the user, example arm only. The route fills it.
    worked: WorkedExample | None = None
    # G4: the why check arm. None for which-blunder and worked items. The route fills it.
    why_arm: WhyArm | None = None
    # G12: the hint arm, own-game items only. The human arm also carries the user's rating
    # for Maia-2. The route fills both.
    hint_arm: HintArm | None = None
    hint_elo: int | None = None
    # G16: set on the session's slide item only. The build marks it.
    play_out: PlayOut | None = None
    # c12c: what went wrong over the slow slide, slide item only. The route clears it with the
    # flag off.
    slide_idea: SlideIdea | None = None


class LeftOff(BaseModel):
    """The first item is the position the last end card showed (design row D18)."""

    item_id: UUID
    question: str


class TodaySession(BaseModel):
    """Answer of `GET /sessions/today`.

    `day` is the user's local date. An empty session has no id and no items.
    """

    day: date
    session_id: UUID | None
    status: TodayStatus
    items: list[TodayItem]
    # Set while the first item is the last end card's position and still unplayed.
    left_off: LeftOff | None = None
    # The D20 arm inside the user's 21-day trial. None outside it. The route sets it.
    how_sure: HowSureArm | None = None


class CardBody(BaseModel):
    """Body of `POST /sessions/card`: the card to train (design row D10)."""

    concept_key: str = Field(max_length=64)


class LossReviewBody(BaseModel):
    """Body of `POST /sessions/loss-review`: the lost game to review (row G13)."""

    game_id: UUID


class TodayEntry(TodaySession):
    """Today's session plus the timezone that chose its day. The cache stores this.

    The route answers with the `TodaySession` fields only.
    """

    timezone: str


MAX_ITEM_MS = 3_600_000
"""One hour. The item clock has no limit, but a longer time is a tab left open."""

MAX_REFUTATIONS = 50
"""Wrong moves on one item. More is a stuck tab, not practice."""


def check_unaided(*, correct: bool, skipped: bool, hints_used: int) -> None:
    """Apply the rule that `correct` means solved with no skip and no hint.

    `AttemptBody` and the guest upload's attempts share it.

    Raises:
        ValueError: When a skipped or hinted attempt is marked correct.
    """
    if correct and skipped:
        raise ValueError("A skipped item cannot be correct.")
    if correct and hints_used > 0:
        raise ValueError("An item solved with a hint cannot be correct.")


class HumanHintSent(BaseModel):
    """Row G12: the hint source of an own-game item with an arm. Null source: no hint shown."""

    source: Literal["human", "engine"] | None = None
    fallback: HintFallback | None = None

    @model_validator(mode="after")
    def _fallback_means_engine(self) -> "HumanHintSent":
        if self.fallback is not None and self.source != "engine":
            raise ValueError("A fallback shows the engine hint.")
        return self


class PlayItOutSent(BaseModel):
    """Row G16: the play-it-out step of a slide item. Win chances are the user's, 0 to 100."""

    outcome: PlayOutcome
    # The user's moves played, up to the 8 of one play-out.
    moves: int = Field(default=0, ge=0, le=8)
    start_win: float | None = Field(default=None, ge=0, le=100)
    end_win: float | None = Field(default=None, ge=0, le=100)
    best_win: float | None = Field(default=None, ge=0, le=100)

    @model_validator(mode="after")
    def _scores_mean_done(self) -> "PlayItOutSent":
        given = {s is not None for s in (self.start_win, self.end_win, self.best_win)}
        if given != {self.outcome == "done"}:
            raise ValueError("The three win chances are set exactly when the step is done.")
        return self


class AttemptBody(BaseModel):
    """The result of one item, sent when the item ends (solved or skipped).

    `correct` means the user solved the item with no wrong move and no hint, as Lichess
    counts a hint as a failure. A skip is never correct.
    """

    item_id: UUID
    correct: bool
    # Hint steps shown, 0 to 3, kept as recorded.
    hints_used: int = Field(ge=0, le=3)
    # The item clock, in milliseconds.
    time_ms: int = Field(ge=0, le=MAX_ITEM_MS)
    skipped: bool = False
    # Refutations shown after wrong moves, and punishments the user found first (D3).
    refutations: int = Field(default=0, ge=0, le=MAX_REFUTATIONS)
    punishments_found: int = Field(default=0, ge=0, le=MAX_REFUTATIONS)
    # D20: how sure the first try was. Stored only in the sure arm inside the trial.
    confidence: Confidence | None = None
    # D23: how the worked example went. A watched example is saved as a skip.
    worked: WorkedSent | None = None
    # G4: set when the browser built a why check. The server stores it by its own arm.
    why_check: WhySent | None = None
    # G12: set on own-game items with a hint arm. The server logs it with its own arm.
    human_hint: HumanHintSent | None = None
    # G16: set on slide items with a play-it-out arm. The server logs it with its own arm.
    play_it_out: PlayItOutSent | None = None
    # c9 PR A: how close a solving own-game move came, 1 within 2 points of best, 0 at 5.
    score: float | None = Field(default=None, ge=0, le=1)

    @model_validator(mode="after")
    def _correct_means_unaided(self) -> "AttemptBody":
        check_unaided(correct=self.correct, skipped=self.skipped, hints_used=self.hints_used)
        if self.score and not self.correct:
            raise ValueError("A score needs a solve.")
        if self.punishments_found > self.refutations:
            raise ValueError("Found punishments cannot outnumber refutations.")
        if self.worked == "watched" and not (self.skipped and self.hints_used == 0):
            raise ValueError("A watched example is saved as a skip with no hint.")
        if self.human_hint and (self.human_hint.source is None) != (self.hints_used == 0):
            raise ValueError("A hint source is set exactly when a hint was shown.")
        return self


class Calibration(BaseModel):
    """Answer of `GET /sessions/calibration` (D20): unskipped answers with a confidence."""

    answers: int
    sure: int
    sure_right: int


class SessionStatus(BaseModel):
    """Answer of the start, attempts and complete routes: the session's status after the call."""

    session_id: UUID
    status: Literal["started", "completed"]


class WeekRhythm(BaseModel):
    """Answer of `GET /sessions/week`: the weekly knight journey on home (design row D4).

    A week starts on Monday in the user's timezone. Each completed session is one hop. There
    is no day streak: a missed day changes nothing, and weeks kept is a total, never a run.
    """

    # The Monday of the user's local week.
    week_start: date
    # Completed sessions this week.
    hops: int
    # The user's weekly target from training settings.
    target: int
    # Weeks, this one included, whose hops reached the current target.
    weeks_kept: int
    # Last week fell short of the target, the user trained before, and this week has no hop.
    fresh_start: bool
    # Positions solved this week: correct, not skipped, before the hint shows the move (D4b).
    solved: int


class TomorrowCard(BaseModel):
    """Tomorrow's first position, shown blurred, and its coach question."""

    epd: str
    question: str


class EndCard(BaseModel):
    """Answer of `GET /sessions/{session_id}/end-card` (design row D18).

    The card arm has tomorrow's position when the user's games gave one. The plain arm never.
    """

    arm: EndArm
    tomorrow: TomorrowCard | None
    # D18b: true when this session asks for an end rating and has none yet.
    ask_rating: bool = False


class EndRatingBody(BaseModel):
    """Body of `POST /sessions/{session_id}/end-rating` (design row D18b)."""

    rating: EndRating
