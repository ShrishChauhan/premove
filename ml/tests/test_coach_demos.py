"""The bake-off set and the remove-a-piece rule."""

from pathlib import Path
from typing import Any

import chess
import chess.engine
import pyarrow as pa
import pyarrow.parquet as pq

from premove_ml import coach_demos as cd
from premove_ml.coach_demos import Probe


def key_piece(loss: int, probes: list[Probe]) -> tuple[str | None, list[str]]:
    """The rule with every piece in the refutation."""
    return cd.key_piece(loss, probes, lambda square: True)


# White plays Qxd5. The knight on f6 guards d5, so the queen falls.
GUARDED = chess.Board("4k3/8/5n2/3p4/8/8/3Q4/4K2R w K - 0 1")
TAKE = chess.Move.from_uci("d2d5")


class MaterialEngine:
    """Scores the board by material after the best capture of the side to move."""

    VALUE = (0, 100, 300, 300, 500, 900, 0)

    def _count(self, board: chess.Board, color: chess.Color) -> int:
        return sum(
            self.VALUE[p.piece_type] * (1 if p.color == color else -1)
            for p in board.piece_map().values()
        )

    def analyse(self, board: chess.Board, limit: Any, game: Any = None) -> dict[str, Any]:
        best, line = self._count(board, board.turn), []
        for move in board.legal_moves:
            after = board.copy(stack=False)
            after.push(move)
            retake = any(m.to_square == move.to_square for m in after.legal_moves)
            value = self._count(after, board.turn)
            if retake:
                value -= self.VALUE[board.piece_type_at(move.from_square) or 6]
            if value > best:
                best, line = value, [move]
        score = chess.engine.PovScore(chess.engine.Cp(best), board.turn)
        return {"score": score, "pv": line}


def test_key_piece_names_the_one_that_excuses_the_move() -> None:
    probes = [Probe("f6", 300, 0), Probe("a8", 200, 400)]
    assert key_piece(400, probes) == ("f6", ["f6"])


def test_key_piece_needs_a_losing_move() -> None:
    assert key_piece(149, [Probe("f6", 0, 0)]) == (None, [])


def test_a_decided_probe_does_not_count() -> None:
    assert key_piece(400, [Probe("d8", 900, 0)]) == (None, [])


def test_three_excuses_explain_nothing() -> None:
    probes = [Probe(s, 0, 0) for s in ("a8", "f6", "h8")]
    assert key_piece(400, probes) == (None, ["a8", "f6", "h8"])


def test_ties_go_to_the_lowest_loss_then_the_square() -> None:
    assert key_piece(400, [Probe("f6", 0, 10), Probe("c6", 0, 10)])[0] == "c6"
    assert key_piece(400, [Probe("f6", 0, 5), Probe("c6", 0, 10)])[0] == "f6"


def test_probe_skips_pawns_kings_and_the_moved_piece() -> None:
    assert sorted(cd.probe_squares(GUARDED, TAKE)) == [chess.H1, chess.F6]


def test_without_drops_the_castling_right_of_a_removed_rook() -> None:
    probe = cd.without(GUARDED, chess.H1, TAKE)
    assert probe is not None
    assert not probe.castling_rights
    assert GUARDED.castling_rights  # the real board is untouched


def test_without_refuses_a_board_that_leaves_the_other_king_in_check() -> None:
    # The black bishop on e4 blocks the white rook. Without it Black is in check, White to move.
    board = chess.Board("4k3/8/8/8/4b3/8/8/K3R3 w - - 0 1")
    assert cd.without(board, chess.E4, chess.Move.from_uci("a1b1")) is None


def test_demo_finds_the_guard() -> None:
    row = {"fen": GUARDED.fen(), "played": "d2d5", "quiet": False}
    out = cd.demo(MaterialEngine(), row)
    assert out["loss_cp"] >= cd.LOSES
    guard = next(p for p in out["probes"] if p["square"] == "f6")
    assert guard["loss"] == 0


def test_set_holds_one_row_per_game_in_both_groups(tmp_path: Path) -> None:
    def row(game: str, ply: int, **kw: Any) -> dict[str, Any]:
        base = {"game_id": game, "ply": ply, "split": "test", "fen_before": chess.STARTING_FEN}
        return base | {"played": "a2a3", "best": "e2e4", "quiet": True, "gap": 20.0} | kw

    rows = [row("a", 1), row("a", 3), row("b", 1), row("c", 1, quiet=False)]
    rows += [row("d", 1, split="train"), row("e", 1, gap=9.0), row("f", 1, best="a2a3")]
    pq.write_table(pa.Table.from_pylist(rows), tmp_path / "rows.parquet")
    table = cd.ordered(tmp_path / "rows.parquet")
    got = cd.pick_set(table)
    assert sorted(r["game_id"] for r in got) == ["a", "b", "c"]
    assert [r["quiet"] for r in got] == [True, True, False]
    assert len(cd.pick_set(table, per_group=1)) == 2
    assert [r["game_id"] for r in cd.fresh(table, {"a"})] == ["b", "c"]


def test_a_piece_outside_the_refutation_is_never_shown() -> None:
    probes = [Probe("a8", 0, 0), Probe("f6", 0, 20)]
    assert cd.key_piece(400, probes, lambda square: square == "f6") == ("f6", ["a8", "f6"])
    assert cd.key_piece(400, probes, lambda square: False)[0] is None


def test_enemy_piece_takes_part_by_moving_or_guarding() -> None:
    assert cd.takes_part(GUARDED, TAKE, ["f6d5"], chess.F6)
    assert not cd.takes_part(GUARDED, TAKE, ["e8e7"], chess.F6)
    # Black plays Rd8-d1+, guarded by the bishop on g4.
    board = chess.Board("3r2k1/8/8/8/6b1/8/PP6/K6R w - - 0 1")
    assert cd.takes_part(board, chess.Move.from_uci("a2a3"), ["d8d1", "h1d1"], chess.G4)


def test_own_piece_takes_part_when_it_falls_even_after_moving() -> None:
    board = chess.Board("4k3/8/7p/6N1/8/8/P7/4K2R w - - 0 1")
    move = chess.Move.from_uci("a2a3")
    assert cd.takes_part(board, move, ["h6g5"], chess.G5)
    assert cd.takes_part(board, move, ["e8e7", "g5f7", "e7f7"], chess.G5)
    assert not cd.takes_part(board, move, ["h6g5"], chess.H1)
