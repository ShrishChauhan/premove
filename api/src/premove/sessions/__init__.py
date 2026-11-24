"""Daily training sessions. `compose` is the pure rule planner (D4 part 2).

`store` fills `PlannerInput` from the database and saves the planned session (D4 part 3a).
`today` returns the user's session for their local day and builds it on first open (D4 part 3b).
`progress` starts a session, saves item results and completes it (D5 part 1).
"""

from premove.sessions.compose import Targets, compose, targets
from premove.sessions.schemas import TodayItem, TodaySession
from premove.sessions.store import SessionExists, load_inputs, save_session
from premove.sessions.today import SetupMissing, local_day, session_seed, today_session
from premove.sessions.types import (
    Focus,
    MoveRow,
    PlannedItem,
    PlannerInput,
    PuzzleRow,
    RatedAttempt,
    SolvedItem,
)

__all__ = [
    "Focus",
    "MoveRow",
    "PlannedItem",
    "PlannerInput",
    "PuzzleRow",
    "RatedAttempt",
    "SessionExists",
    "SetupMissing",
    "SolvedItem",
    "Targets",
    "TodayItem",
    "TodaySession",
    "compose",
    "load_inputs",
    "local_day",
    "save_session",
    "session_seed",
    "targets",
    "today_session",
]
