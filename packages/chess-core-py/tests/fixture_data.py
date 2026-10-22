"""Helpers for the shared fixtures in packages/chess-core/fixtures/. Only tests import this module."""

import json
import math
from pathlib import Path
from typing import Any

from premove_chess import Cp, Eval, Mate

# The TypeScript package owns the fixtures. The Python port reads them in place.
FIXTURES = Path(__file__).resolve().parents[2] / "chess-core" / "fixtures"


def read_text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def read_fixture(name: str) -> Any:
    return json.loads(read_text(name))


def eval_from_json(raw: dict[str, Any]) -> Eval:
    """Turns a fixture eval, `{ kind, cp }` or `{ kind, mate }`, into `Cp` or `Mate`."""
    if raw["kind"] == "mate":
        return Mate(raw["mate"])
    return Cp(raw["cp"])


def js_round(value: float) -> int:
    """JavaScript `Math.round`: halves round up. Python `round` sends halves to the even side."""
    return math.floor(value + 0.5)
