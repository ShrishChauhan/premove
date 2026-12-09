"""Golden cases: the 30 claims Shrish audited by hand in G0 (fixtures/coach-golden-v2.json).

CI runs the claims the board decides alone. Engine claims (best_move, move_quality, eval,
line, mate_in, theme) need Stockfish, so the G1b rerun scores them.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from premove_chess import Cp, Eval
from premove_ml.coach_claims import Claim, verify

ROWS: list[dict[str, Any]] = json.loads(
    (Path(__file__).parent / "fixtures" / "coach-golden-v2.json").read_text("utf-8")
)
BOARD_TYPES = ("piece_on", "attacks", "hanging", "pin", "discovered", "check", "capture")
KNOWN = {11, 25}
"""The hand audit scored the sentence, the judge the claim. The claim itself is true."""


class Level:
    """No engine: every position is level with no line, so a capture line is the capture."""

    def analyse(self, fen: str) -> tuple[Eval, list[str]]:
        return Cp(0), []


def _verdict(row: dict[str, Any]) -> str:
    fields = {k: v for k, v in row["claim"].items() if k != "type"}
    return verify(Claim(1, row["claim"]["type"], fields), row["fen"], row["move_uci"], Level())


BOARD = [r for r in ROWS if r["claim"]["type"] in BOARD_TYPES]


def test_fixture_holds_the_whole_audit() -> None:
    assert [r["audit_id"] for r in ROWS] == list(range(1, 31))
    assert len(BOARD) == 12


@pytest.mark.parametrize("row", BOARD, ids=[f"claim{r['audit_id']}" for r in BOARD])
def test_board_claims_match_the_hand_audit(row: dict[str, Any]) -> None:
    want = "correct" if row["audit_id"] in KNOWN else row["hand"]
    assert _verdict(row) == want


def test_claim5_flips_to_incorrect() -> None:
    row = ROWS[4]
    assert row["claim"]["type"] == "hanging"
    assert row["judge_g0"] == "correct"
    assert _verdict(row) == "incorrect"


def test_claim19_stays_correct() -> None:
    row = ROWS[18]
    assert row["claim"]["type"] == "hanging"
    assert _verdict(row) == "correct"
