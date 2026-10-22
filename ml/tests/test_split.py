from collections import Counter

import duckdb

from premove_ml.split import SPLIT_SQL, split_of


def synthetic_ids(n: int) -> list[str]:
    return [f"p{i:06d}" for i in range(n)]


def test_split_of_is_stable_for_the_same_id() -> None:
    assert split_of("00008") == split_of("00008")


def test_shares_are_close_to_80_10_10() -> None:
    counts = Counter(split_of(i) for i in synthetic_ids(10_000))
    assert abs(counts["train"] / 10_000 - 0.80) < 0.01
    assert abs(counts["validation"] / 10_000 - 0.10) < 0.01
    assert abs(counts["test"] / 10_000 - 0.10) < 0.01


def test_sql_rule_matches_python_rule() -> None:
    ids = synthetic_ids(1_000)
    con = duckdb.connect()
    con.execute("CREATE TABLE t (PuzzleId VARCHAR)")
    con.executemany("INSERT INTO t VALUES (?)", [[i] for i in ids])
    rows = con.execute(f"SELECT PuzzleId, {SPLIT_SQL} FROM t").fetchall()
    assert {pid: split for pid, split in rows} == {i: split_of(i) for i in ids}


def test_known_ids_keep_their_split() -> None:
    # Pinned from md5 by hand. A failure means rule v1 changed and the frozen split moved.
    pinned = {
        "00008": "train",  # bucket 76
        "0000D": "train",  # bucket 24
        "000hf": "validation",  # bucket 81
        "p000009": "validation",  # bucket 86
        "p000003": "test",  # bucket 94
        "p000004": "test",  # bucket 96
    }
    assert {pid: split_of(pid) for pid in pinned} == pinned
