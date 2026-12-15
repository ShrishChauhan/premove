import csv
import json
from pathlib import Path

from premove_ml.audit_ui import HIDDEN, Audit
from premove_ml.receipt_audit import (
    LABEL_FIELDS,
    grade,
    pick,
    played_games,
    receipts,
    summary,
    write_audit,
)

# White's knight on e5 is attacked by the pawn on d6. Kings stand apart.
LOOSE = "4k3/8/3p4/4N3/8/8/8/4K3 w - - 0 1"


def _row(uci: str, after_cp: int, game: str = "g1", mover: str = "p1") -> dict[str, object]:
    return {
        "game_id": game,
        "ply": 21,
        "speed": "rapid",
        "fen_before": LOOSE,
        "uci": uci,
        "mover": "w",
        "mover_id": mover,
        "eval_before_cp": 0,
        "eval_before_mate": None,
        "eval_after_cp": after_cp,
        "eval_after_mate": None,
        "played_at": "2026-11-01 05:30:00+00:00",
    }


def test_grade_uses_the_dump_evals_from_whites_view() -> None:
    assert grade(LOOSE, "e5f3", 0, None, 0, None) == "good"
    assert grade(LOOSE, "e1e2", 0, None, -400, None) == "blunder"


def test_grade_skips_a_move_without_an_eval_before() -> None:
    assert grade(LOOSE, "e5f3", None, None, 0, None) is None


def test_a_good_escape_is_held_and_names_the_square_before() -> None:
    [found] = receipts([_row("e5f3", 0)])
    assert found["kind"] == "held"
    assert found["claim"].startswith("Held. Move 11. Your knight on e5 was under attack.")
    assert found["move"] == "Nf3"


def test_a_graded_miss_is_not_yet_and_names_the_square_after() -> None:
    [found] = receipts([_row("e1e2", -400)])
    assert found["kind"] == "not yet"
    assert "your knight on e5 was loose" in found["claim"]
    assert "4k3/8/3p4/4N3/8/8/4K3/8_b" in found["analysis_url_b"]


def test_pick_keeps_one_receipt_per_game_and_per_player() -> None:
    found = receipts(
        [
            _row("e1e2", -400, game="g1", mover="p1"),
            _row("e1e2", -400, game="g2", mover="p1"),
            _row("e1e2", -400, game="g3", mover="p2"),
            _row("e5f3", 0, game="g4", mover="p3"),
        ]
    )
    picked = pick(found, per_kind=5, seed=1)
    assert sorted(r["game_id"] for r in picked) in (["g1", "g3", "g4"], ["g2", "g3", "g4"])
    assert len({r["mover_id"] for r in picked}) == 3


def test_pick_skips_the_games_of_an_earlier_round() -> None:
    found = receipts([_row("e1e2", -400, game=g, mover=g) for g in ("g1", "g2", "g3")])
    picked = pick(found, per_kind=5, seed=1, skip=frozenset({"g2"}))
    assert sorted(r["game_id"] for r in picked) == ["g1", "g3"]


def test_played_games_reads_every_earlier_round(tmp_path: Path) -> None:
    for name, games in (("v1.csv", ["g1", "g2"]), ("v2.csv", ["g3"])):
        with (tmp_path / name).open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, ["id", "game_id"])
            writer.writeheader()
            writer.writerows({"id": g, "game_id": g} for g in games)
    found = played_games([tmp_path / "v1.csv", tmp_path / "v2.csv"])
    assert found == frozenset({"g1", "g2", "g3"})
    assert played_games([]) == frozenset()


def _labels(n: int) -> list[dict[str, str]]:
    rows = []
    for i in range(n):
        kind = "held" if i % 2 else "not yet"
        url = "https://lichess.org/analysis/" + LOOSE.replace(" ", "_")
        rows.append(
            {f: "" for f in LABEL_FIELDS}
            | {"id": str(i), "kind": kind, "move": "Nf3", "analysis_url": url}
            | {"analysis_url_b": url, "sentence": "s", "claim": "c", "confidence": "sure"}
            | {"verdict": "incorrect" if i == 3 else "correct", "meaning": "pin" if i == 3 else ""}
        )
    return rows


def test_write_audit_hides_claudes_labels_and_shows_two_boards(tmp_path: Path) -> None:
    assert write_audit(_labels(50), tmp_path, seed=1, size=10) == 10
    with (tmp_path / "audit-claims.csv").open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 10 and all(not r["your_verdict"] for r in rows)
    assert sum(r["kind"] == "held" for r in rows) == 5
    hidden = json.loads((tmp_path / HIDDEN).read_text("utf-8"))
    assert set(hidden) == {f"claim-{r['audit_id']}" for r in rows}
    items = Audit(tmp_path).items()
    assert all(it["board_b"] and not it["reveal"] for it in items)


def test_summary_counts_wrong_receipts_against_the_gate() -> None:
    result = summary(_labels(50))
    assert result == {
        "receipts": 50,
        "wrong": 1,
        "gate_pass": True,
        "wrong_by_kind": {"held": 1},
        "failures": {"pin": 1},
    }
