"""Request and response bodies of the focus routes."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict

from premove.focus.checkin import State
from premove.focus.column import ColumnKind
from premove.focus.proposal import FocusSource
from premove.focus.receipt import Outcome
from premove.focus.today import Arm
from premove.sessions.types import Focus
from premove_chess import Color


class FocusActive(BaseModel):
    """The focus that covers the user's local today."""

    kind: Focus
    label: str
    # The last local day of the focus.
    ends_on: date


class FocusStatus(BaseModel):
    """Answer of `GET /focus`. `due` is true when no focus covers today."""

    due: bool
    active: FocusActive | None


class FocusProposal(BaseModel):
    """One ranked focus with its evidence sentence."""

    kind: Focus
    label: str
    misses: int
    evidence: str


class FocusChoice(BaseModel):
    """One focus the user can pick."""

    kind: Focus
    label: str


class CheckInAnswer(FocusStatus):
    """Answer of `GET /focus/check-in`: the status plus both check-in turns.

    `state` is the first turn. `propose_text` is empty in `ask`. Every sentence comes
    from a template filled with counts from stored engine facts.
    """

    state: State
    # The analyzed games the evidence comes from, at most 20.
    games: int
    proposals: list[FocusProposal]
    choices: list[FocusChoice]
    propose_text: list[str]
    ask_text: list[str]


class FocusBody(BaseModel):
    """Body of `PUT /focus`."""

    model_config = ConfigDict(extra="forbid")

    focus: Focus


class FocusSaved(BaseModel):
    """Answer of `PUT /focus`: the agreed focus and the confirm line."""

    kind: Focus
    label: str
    source: FocusSource
    starts_on: date
    ends_on: date
    confirm: str


class GameReceipt(BaseModel):
    """One moment from a real game where the focus cue came up.

    `fen` is the position after the move, for a read-only board. `text` and `sample` come
    from templates filled with board and engine facts.
    """

    played_at: datetime
    speed: str
    color: Color
    outcome: Outcome
    move_number: int
    move_uci: str
    fen: str
    text: str
    sample: str


class ReceiptAnswer(BaseModel):
    """Answer of `GET /focus/receipt`. `receipt` is null when no game shows the cue yet."""

    receipt: GameReceipt | None


class MondayColumn(BaseModel):
    """The user's Monday column (design row D25): one held moment and the week around it.

    `fen` is the position after the move, for a read-only board. `paragraph` and `watch`
    come from templates filled with board and engine facts.
    """

    kind: ColumnKind
    title: str
    played_at: datetime
    speed: str
    color: Color
    move_number: int
    move_uci: str
    fen: str
    paragraph: str
    watch: str


class ColumnAnswer(BaseModel):
    """Answer of `GET /focus/column`. `column` is null on other days or with no held moment."""

    column: MondayColumn | None


class ThinStart(BaseModel):
    """Today for a user with under 5 imported games (design row D24).

    `moment` is the certified moment Today leads with, null when no game shows one yet.
    `bar` is the line under the 5-step bar, such as "3 more games and they lead every session."
    """

    # Imported games, analyzed or not.
    games: int
    left: int
    bar: str
    moment: GameReceipt | None


class StartAnswer(BaseModel):
    """Answer of `GET /focus/start`. `start` is null at 5 or more imported games."""

    start: ThinStart | None


class TodayFocus(BaseModel):
    """Today's focus offer (design row D13).

    `reason` is the pick's evidence sentence from stored engine facts. `chosen` is the theme
    that steers today's session: null until the user picks in the `choice` arm, the pick
    in the `assigned` arm.
    """

    day: date
    arm: Arm
    pick: FocusChoice
    other: FocusChoice
    reason: str
    chosen: Focus | None


class TodayFocusAnswer(BaseModel):
    """Answer of `GET` and `PUT /focus/today`. `offer` is null when no offer shows today."""

    offer: TodayFocus | None
