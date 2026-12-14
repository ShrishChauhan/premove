"""Tests for the MATE strategy reader (G6a): zip streaming, parsing, sampling, facts."""

import json
import zipfile
from pathlib import Path

from premove_ml.mate_sample import draw, facts, parse_item, rule_group, text_group

FEN = "R7/8/P7/5kp1/6p1/6K1/r5P1/8 w - - 1 43"


def _record(fen: str, a: str, b: str, better: str) -> str:
    text = f'The FEN of the given chess board is "{fen}". Which move is better? '
    text += f"MoveA:{a} Control the board. MoveB:{b} Gain space here. "
    return json.dumps({"instruction": "x", "input": text, "output": f"Move{better}:{a}"})


def _zip(tmp_path: Path) -> Path:
    path = tmp_path / "s.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(
            "strategy/a.jsonl", "\n".join(_record(FEN, "a8f8", "a6a7", "A") for _ in range(3))
        )
        z.writestr(
            "strategy/b.jsonl", "\n".join(_record(FEN, "a8b8", "a6a7", "A") for _ in range(4))
        )
        z.writestr("strategy/.DS_Store", "junk")
        z.writestr("__MACOSX/strategy/._a.jsonl", "junk")
    return path


def test_parse_item_reads_fen_moves_and_choice() -> None:
    item = parse_item(json.loads(_record(FEN, "a8f8", "a6a7", "A")))
    assert item["fen"] == FEN
    assert item["moves"] == [["a8f8", "Control the board."], ["a6a7", "Gain space here."]]
    assert item["better"] == "a8f8"


def test_draw_skips_junk_and_is_fixed_for_a_seed(tmp_path: Path) -> None:
    path = _zip(tmp_path)
    sample, total, phrasings = draw(path, n=5, seed=6)
    assert total == 7
    assert len(sample) == 5
    assert sample == draw(path, n=5, seed=6)[0]
    assert phrasings == {"Control the board.": 7, "Gain space here.": 7}
    assert {s["file"] for s in sample} <= {"strategy/a.jsonl", "strategy/b.jsonl"}


def test_facts_check_capture_and_mobility() -> None:
    rook = facts(FEN, "a8f8")
    assert rook["legal"] and rook["check"] and not rook["capture"]
    # a8 sees b8-h8, a7 and a6. f8 sees a8-e8, g8, h8, f7, f6 and f5.
    assert (rook["mobility_before"], rook["mobility_after"]) == (9, 10)
    pawn = facts(FEN, "a6a7")
    assert pawn["piece"] == "P" and pawn["pawn_rank"] == 7
    assert not facts(FEN, "a8a1")["legal"]


def test_text_group_reads_the_five_groups() -> None:
    assert text_group("Sacrifice a piece to open a file near the enemy king") == "king_safety"
    assert text_group("A white pawn advance creates space on the kingside.") == "space"
    assert text_group("The pawn captures another pawn, altering the structure.") == "structure"
    assert text_group("Trade a lower-value piece for a higher-value one.") == "material"
    assert text_group("Move the piece to a stronger square.") == "activity"


def test_rule_group_follows_the_move_type() -> None:
    assert rule_group(FEN, "a6a7") == "space"
    assert rule_group(FEN, "a8f8") == "activity"
    # Pawn takes pawn, bishop takes rook, and a defended capture next to the king.
    assert rule_group("4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1", "e4d5") == "structure"
    assert rule_group("4k3/8/8/3r4/8/1B6/8/4K3 w - - 0 1", "b3d5") == "material"
    assert rule_group("6k1/5pp1/8/8/8/8/8/R3K2Q w - - 0 1", "h1g1") == "activity"
    assert rule_group("6k1/5p2/6p1/8/8/8/8/4K1Q1 w - - 0 1", "g1g6") == "king_safety"
