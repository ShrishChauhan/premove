"""Every tag of one user move. A port of `moveFacts` in `packages/chess-core/src/report-facts.ts`."""

from dataclasses import dataclass, field
from typing import Literal

from premove_chess.analysis_jobs import AnalysisJob
from premove_chess.board_tags import Center, center, hangs_piece, missed_capture, split_obvious
from premove_chess.clock import ClockBucket, clock_bucket
from premove_chess.move_tags import (
    Criticality,
    ErrorClass,
    Phase,
    TimeUse,
    criticality,
    error_class,
    phase,
    time_use,
)
from premove_chess.types import Eval, Game, Line, Mate
from premove_chess.win_chance import mover_drop

type Motif = Literal["hangs-piece", "missed-capture"]
"""A board fact that the report counts only on inaccuracies or worse."""


@dataclass(frozen=True, slots=True)
class AnalyzedMove:
    """The evals for one user move, from the engine or from Lichess.

    Attributes:
        game_id: The Lichess game id.
        ply: The move's ply.
        source: Where the evals come from.
        eval_before: Best eval before the move, from White's view.
        eval_after: Eval after the move the user played, from White's view.
        lines: The top 2 lines before the move. Lichess evals have none.
    """

    game_id: str
    ply: int
    source: Literal["engine", "lichess"]
    eval_before: Eval
    eval_after: Eval
    lines: list[Line] | None = None


@dataclass(frozen=True, slots=True)
class MoveFacts:
    """Every tag of one user move that the report cards count.

    Attributes:
        game_id: The Lichess game id.
        ply: The move's ply.
        drop: The mover's drop in win chance, in points from 0 to 100.
        error_class: The grade of the move.
        missed_mate: The mover had a forced mate before the move and none after it.
        phase: The phase of the game.
        center: The center before the move.
        motifs: Board facts, set only on inaccuracies or worse.
        clock_bucket: None for a game without clocks.
        criticality: None for a move without engine lines, such as a Lichess eval.
        time_use: A mismatch between time spent and the position, or None.
    """

    game_id: str
    ply: int
    drop: float
    error_class: ErrorClass
    missed_mate: bool
    phase: Phase
    center: Center
    motifs: list[Motif] = field(default_factory=list)
    clock_bucket: ClockBucket | None = None
    criticality: Criticality | None = None
    time_use: TimeUse | None = None


_GRADES: list[ErrorClass] = ["good", "inaccuracy", "mistake", "blunder"]


def move_facts(game: Game, job: AnalysisJob, analysis: AnalyzedMove) -> MoveFacts:
    """Collects every tag of one user move.

    Args:
        game: The parsed game.
        job: The move's analysis job. It gives the positions before and after the move.
        analysis: The move's evals and lines.

    Returns:
        The move facts. A missed mate grades at least `mistake`. Motifs are set only on
        inaccuracies or worse.
    """
    fen_before, ply = job.fen_before, job.ply
    before, after, lines = analysis.eval_before, analysis.eval_after, analysis.lines
    mover = -1 if fen_before.split(" ")[1] == "b" else 1
    missed_mate = _has_mate(before, mover) and not _has_mate(after, mover)
    grade = error_class(fen_before, before, after)
    # Win chance treats a won position as nearly 100, so a lost mate can grade as good.
    if missed_mate and _GRADES.index(grade) < _GRADES.index("mistake"):
        grade = "mistake"
    best = lines[0].uci if lines else None
    # Python moves[-1] is the last move, so ply 0 has no previous move.
    previous = game.moves[ply - 1] if 1 <= ply <= len(game.moves) else None
    position = split_obvious(criticality(fen_before, lines), fen_before, best or "", previous)
    motifs: list[Motif] = []
    if grade != "good":
        if hangs_piece(job.fen_after):
            motifs.append("hangs-piece")
        if best and missed_capture(fen_before, job.uci, best):
            motifs.append("missed-capture")
    return MoveFacts(
        game_id=job.game_id,
        ply=ply,
        drop=mover_drop(fen_before, before, after),
        error_class=grade,
        missed_mate=missed_mate,
        phase=phase(game, ply),
        center=center(fen_before),
        motifs=motifs,
        clock_bucket=clock_bucket(game, ply),
        criticality=position,
        time_use=time_use(game, ply, position),
    )


# Mate 0 after a move means the mover just mated, so it counts as a mate for the mover.
def _has_mate(value: Eval, mover: int) -> bool:
    if not isinstance(value, Mate):
        return False
    sign = (value.mate > 0) - (value.mate < 0)
    return value.mate == 0 or sign == mover
