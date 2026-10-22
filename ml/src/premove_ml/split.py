"""Frozen train, validation and test split by a hash of the puzzle id.

Rule v1: take the first 8 hex digits of md5(id) as an integer, then mod 100.
Buckets 0 to 79 are train, 80 to 89 validation, 90 to 99 test.
md5 gives the same value in every language and DuckDB version, so the split never moves.
"""

import hashlib
from typing import Literal

Split = Literal["train", "validation", "test"]

SPLIT_RULE_VERSION = "v1"

# The same rule in DuckDB SQL, for the PuzzleId column. '0x' plus 8 hex digits casts to an
# unsigned integer, so no Python runs per row. tests/test_split.py checks both rules agree.
SPLIT_SQL = """CASE
    WHEN ('0x' || substr(md5(PuzzleId), 1, 8))::UBIGINT % 100 < 80 THEN 'train'
    WHEN ('0x' || substr(md5(PuzzleId), 1, 8))::UBIGINT % 100 < 90 THEN 'validation'
    ELSE 'test'
END"""


def split_of(puzzle_id: str) -> Split:
    """Return the split for one puzzle id under rule v1.

    Args:
        puzzle_id: Lichess PuzzleId, for example "00008".

    Returns:
        "train", "validation" or "test".
    """
    bucket = int(hashlib.md5(puzzle_id.encode()).hexdigest()[:8], 16) % 100
    if bucket < 80:
        return "train"
    if bucket < 90:
        return "validation"
    return "test"
