"""Gate 2 scoring: the other move, the sign, and the summary."""

from collections.abc import Sequence

import chess
import numpy as np
import pytest

from premove_chess.concept_delta import INPUTS
from premove_ml import concept_ebm_labels as cl
from premove_ml.concept_relevance import Finding

# White knight on c3 can reach the d5 outpost. Black has no c or e pawn to chase it.
BOARD = chess.Board("4k3/pp3ppp/3p4/8/4P3/2N5/PPP2PPP/4K3 w - - 0 1")
D5 = Finding("outpost", chess.WHITE, chess.D5)


def per_point(x: np.ndarray, columns: Sequence[int]) -> float:
    """A model where each lost unit of the mover's finding costs 2 points."""
    return float(-2 * x[0, list(columns)].sum())


def test_state_tells_an_empty_outpost_from_a_held_one() -> None:
    assert cl.state(BOARD, D5) == 1
    assert cl.state(cl._after(BOARD, "c3d5"), D5) == 2


def test_contrast_picks_a_move_that_changes_the_finding() -> None:
    found = cl.contrast(BOARD, "c3d5", D5)
    assert found is not None
    uci, row, change = found
    assert uci != "c3d5"
    assert change == -1
    assert row["outpost_held_own"] == -1


def test_score_is_zero_when_no_move_changes_the_finding() -> None:
    far = Finding("half_open_file", chess.BLACK, 0)  # no such finding, and no move makes it
    assert cl.contrast(BOARD, "c3d5", far) is None
    assert cl.finding_score(BOARD, "c3d5", far, per_point) == 0.0


def test_losing_the_movers_finding_scores_positive() -> None:
    def held_only(x: np.ndarray, columns: Sequence[int]) -> float:
        assert INPUTS[columns[-1]] == "outpost_held_own"
        return float(-2 * x[0, columns[-1]])

    assert cl.finding_score(BOARD, "c3d5", D5, held_only) == 2.0


def test_an_opponent_finding_that_goes_away_scores_positive(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    f = Finding("outpost", chess.BLACK, chess.D4)
    row = dict.fromkeys(INPUTS, 0.0) | {"outpost_opp": -1.0}
    monkeypatch.setattr(cl, "contrast", lambda board, best, finding: ("a2a3", row, -1))
    # Without the opponent's outpost the mover loses 3 points less.
    score = cl.finding_score(BOARD, "c3d5", f, lambda x, c: float(3 * x[0, list(c)].sum()))
    assert score == 3.0


def test_ebm_scorer_takes_out_the_findings_own_terms_and_pairs() -> None:
    terms = {
        "intercept": 1.0,
        "terms": [
            {"inputs": ["outpost_own"], "edges": [[-0.5]], "scores": [4.0, 0.0]},
            {"inputs": ["see"], "edges": [[0.5]], "scores": [0.0, 9.0]},
            {
                "inputs": ["outpost_own", "see"],
                "edges": [[-0.5], [0.5]],
                "scores": [[0.0, 2.0], [0.0, 0.0]],
            },
        ],
    }
    x = np.zeros((1, len(INPUTS)))
    x[0, INPUTS.index("outpost_own")], x[0, INPUTS.index("see")] = -1, 3
    assert cl.ebm_scorer(terms)(x, [INPUTS.index("outpost_own")]) == 6.0


def test_gate_needs_both_checks_on_both_sources() -> None:
    def rows(source: str, good: float) -> list[dict[str, object]]:
        base = {"source": source, "changes": True, "lightgbm": 0.0, "pieces": 20}
        return [
            base | {"meaningful": True, "ebm": good},
            base | {"meaningful": False, "ebm": 0.0},
        ]

    arms = ("ebm", "lightgbm")
    assert cl.summarize(rows("g5d", 1.0) + rows("round2", 1.0), arms)["gate_2"]
    assert not cl.summarize(rows("g5d", 1.0) + rows("round2", -1.0), arms)["gate_2"]
