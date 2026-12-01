"""Hand-labeled check on hand-built games and labels. No network, no real model."""

import csv
from pathlib import Path
from typing import Any

import chess
import numpy as np
import numpy.typing as npt
import pytest

from premove_chess.themes import Theme
from premove_ml.hand_check import (
    SHEET_COLUMNS,
    Candidate,
    candidates,
    cut_line,
    features_row,
    main,
    read_labels,
    score_rows,
    uci_line,
    write_sheet,
)
from premove_ml.theme_lgbm import INPUT_COLUMNS, PATTERN_THEMES

# White to move. The h5 rook can take the undefended c5 knight.
FREE_KNIGHT = "4k3/8/8/2n4R/8/8/8/4K3 w - - 0 1"


def test_uci_line_converts_san_from_the_position() -> None:
    assert uci_line(chess.Board(), "e4 e5 Nf3 Nc6") == ["e2e4", "e7e5", "g1f3", "b8c6"]


def test_uci_line_stops_at_the_first_bad_move() -> None:
    assert uci_line(chess.Board(), "e4 e5 Ke3 Nc6") == ["e2e4", "e7e5"]


def test_uci_line_leaves_the_board_unchanged() -> None:
    board = chess.Board()
    uci_line(board, "e4")
    assert board == chess.Board()


def test_cut_line_keeps_at_most_four_solver_moves() -> None:
    line = [f"m{i}" for i in range(12)]
    assert cut_line(line) == line[:7]
    assert cut_line(line[:5]) == line[:5]
    assert cut_line(line, max_solver_moves=1) == line[:1]


def _game(game_id: str, user_white: bool, analysis: list[dict[str, Any]]) -> dict[str, Any]:
    user = {"user": {"name": "thibault", "id": "thibault"}}
    other = {"user": {"name": "other", "id": "other"}}
    return {
        "id": game_id,
        "players": {"white": user if user_white else other, "black": other if user_white else user},
        "moves": "e4 e5 Nf3 Nc6 Bc4 Nd4",
        "analysis": analysis,
    }


def _judged(name: str, variation: str) -> dict[str, Any]:
    return {"eval": 0, "best": "x", "variation": variation, "judgment": {"name": name}}


def test_candidates_keep_only_judged_user_moves_with_a_variation() -> None:
    plain: dict[str, Any] = {"eval": 10}
    analysis = [
        _judged("Mistake", "d4 d5"),  # ply 1, white: the user
        _judged("Blunder", "Nf6 Nc3"),  # ply 2, black: the opponent
        plain,  # ply 3, user, no judgment
        {"eval": 0, "judgment": {"name": "Inaccuracy"}},  # ply 4, opponent, no variation
        _judged("Inaccuracy", "Bb5 a6"),  # ply 5, user, quiet best line stays in
        plain,
    ]
    found = candidates([_game("g1", True, analysis)], "thibault", limit=10)
    assert [(c.game_id, c.ply, c.judgment) for c in found] == [
        ("g1", 1, "Mistake"),
        ("g1", 5, "Inaccuracy"),
    ]
    first = found[0]
    assert first.fen == chess.STARTING_FEN
    assert first.line == ["d2d4", "d7d5"]
    assert first.url == "https://lichess.org/g1#0"


def test_candidates_put_blunders_and_mistakes_first_then_cap() -> None:
    analysis = [
        _judged("Inaccuracy", "d4"),
        {},
        _judged("Blunder", "d3"),
        {},
        _judged("Mistake", "c3"),
    ]
    games = [_game("g1", True, analysis)]
    found = candidates(games, "thibault", limit=2)
    assert [c.judgment for c in found] == ["Blunder", "Mistake"]
    assert candidates(games, "thibault", limit=2) == found  # fixed order


def test_candidates_find_the_user_as_black() -> None:
    analysis = [{}, _judged("Mistake", "Nf6"), {}, {}, {}, {}]
    found = candidates([_game("g2", False, analysis)], "thibault", limit=10)
    assert [c.ply for c in found] == [2]


def test_features_row_follows_the_input_columns() -> None:
    board = chess.Board(FREE_KNIGHT)
    x, rules = features_row(board, ["h5c5"])
    assert x.shape == (len(INPUT_COLUMNS),)
    assert x.dtype == np.float32
    assert "hangingPiece" in rules
    assert x[INPUT_COLUMNS.index("rule_hangingPiece")] == 1.0
    assert x[INPUT_COLUMNS.index("line_captures")] == 1.0


def _sheet_row(**kw: str) -> dict[str, str]:
    row = dict.fromkeys(SHEET_COLUMNS, "")
    row.update(kw)
    return row


def test_sheet_round_trips_and_starts_with_empty_final_labels(tmp_path: Path) -> None:
    c = Candidate("g1", 1, "Mistake", FREE_KNIGHT, ["h5c5"], "https://lichess.org/g1#0")
    path = tmp_path / "hand-labels.csv"
    write_sheet([c], path)
    with path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert list(rows[0]) == list(SHEET_COLUMNS)
    assert rows[0]["line"] == "h5c5"
    assert rows[0]["labels"] == ""
    assert rows[0]["draft_labels"] == ""


def test_read_labels_refuses_unlabeled_rows(tmp_path: Path) -> None:
    path = tmp_path / "hand-labels.csv"
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=SHEET_COLUMNS)
        writer.writeheader()
        writer.writerow(_sheet_row(game_id="g1", ply="1", fen=FREE_KNIGHT, line="h5c5"))
    with pytest.raises(ValueError, match="row 1 has no labels"):
        read_labels(path)


def test_read_labels_refuses_unknown_themes(tmp_path: Path) -> None:
    path = tmp_path / "hand-labels.csv"
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=SHEET_COLUMNS)
        writer.writeheader()
        writer.writerow(
            _sheet_row(game_id="g1", fen=FREE_KNIGHT, line="h5c5", labels="zwischenzug")
        )
    with pytest.raises(ValueError, match="unknown theme"):
        read_labels(path)


class FakeModels:
    """Says hangingPiece when the line captures, nothing else."""

    def predict(self, x: npt.NDArray[np.float32]) -> dict[Theme, npt.NDArray[np.bool_]]:
        captures = x[:, INPUT_COLUMNS.index("line_captures")] > 0
        return {
            t: captures if t == "hangingPiece" else np.zeros(len(x), bool) for t in PATTERN_THEMES
        }


def test_score_rows_counts_both_methods_none_rows_and_changes() -> None:
    rows = [
        # The rules and the fake model both find the free knight. True label.
        _sheet_row(
            fen=FREE_KNIGHT, line="h5c5", labels="hangingPiece", draft_labels="hangingPiece"
        ),
        # Labeled none. Both methods fire on the capture: a false positive on a quiet row.
        _sheet_row(
            fen=FREE_KNIGHT, line="h5c5", labels="none", draft_labels="hangingPiece", changed="yes"
        ),
        # Quiet king move, labeled none. Nothing fires.
        _sheet_row(fen=FREE_KNIGHT, line="e1e2", labels="none", draft_labels="none"),
    ]
    result = score_rows(rows, FakeModels())
    assert result["rows"] == 3
    assert result["none_rows"] == 2
    assert result["changed"] == 1
    for method in ("rules", "lightgbm"):
        assert result[method]["themes"]["hangingPiece"]["tp"] == 1
        assert result[method]["themes"]["hangingPiece"]["fp"] == 1
        assert result[method]["none_false_positive_rate"] == pytest.approx(0.5)
        # Only hangingPiece has a positive row: tp 1, fp 1, so F1 2/3. Themes with no
        # support stay out of this mean instead of counting as 0.
        assert result[method]["supported_themes"] == ["hangingPiece"]
        assert result[method]["macro_f1_supported"] == pytest.approx(2 / 3)


class ForkEverywhere:
    """Says fork on every row and never hangingPiece."""

    def predict(self, x: npt.NDArray[np.float32]) -> dict[Theme, npt.NDArray[np.bool_]]:
        return {t: np.full(len(x), t == "fork") for t in PATTERN_THEMES}


def test_score_rows_served_takes_hanging_piece_from_rules_and_the_rest_from_the_model() -> None:
    rows = [
        _sheet_row(
            fen=FREE_KNIGHT, line="h5c5", labels="hangingPiece", draft_labels="hangingPiece"
        ),
    ]
    result = score_rows(rows, ForkEverywhere())
    served = result["served"]["themes"]
    # The rules find the free knight. The model never says hangingPiece.
    assert served["hangingPiece"]["tp"] == 1
    assert result["lightgbm"]["themes"]["hangingPiece"]["fn"] == 1
    # fork comes from the model, so the served method repeats its false positive.
    assert served["fork"]["fp"] == 1
    assert result["rules"]["themes"]["fork"]["fp"] == 0


def test_sheet_never_overwrites_a_labeled_sheet(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "hand-labels.csv"
    labeled = "labels\nfork\n"
    path.write_text(labeled, "utf-8")
    assert main(["sheet", "--sheet", str(path)]) == 1
    assert "--force" in capsys.readouterr().err
    assert path.read_text("utf-8") == labeled
