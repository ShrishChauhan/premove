from premove_ml.column_audit import columns

# White's knight on e5 is attacked by the pawn on d6. Kings stand apart.
LOOSE = "4k3/8/3p4/4N3/8/8/8/4K3 w - - 0 1"


def _row(uci: str, game: str, played_at: str, mover: str = "p1") -> dict[str, object]:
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
        "eval_after_cp": 0,
        "eval_after_mate": None,
        "played_at": played_at,
    }


def test_a_held_move_in_the_week_heads_the_column() -> None:
    [row] = columns([_row("e5f3", "g1", "2026-11-03 05:30:00+00:00")], 30, 1)

    assert (row["kind"], row["move"], row["title"]) == ("headline", "Nf3", "Your move of the week")
    assert row["paragraph"].startswith("Move 11. Your knight on e5 was under attack.")
    assert row["week"] == "held knight e5, move 11 Nf3"
    assert row["analysis_url"].startswith("https://lichess.org/analysis/")


def test_a_week_without_a_held_move_shows_an_earlier_one() -> None:
    rows = [
        _row("e5f3", "g1", "2026-11-01 05:30:00+00:00"),
        # A good move that leaves the knight loose is not a moment.
        _row("e1e2", "g2", "2026-11-20 05:30:00+00:00"),
    ]

    [row] = columns(rows, 30, 1)

    assert (row["kind"], row["move"], row["week"]) == ("quiet", "Nf3", "")


def test_a_player_without_a_held_move_gets_no_column() -> None:
    assert columns([_row("e1e2", "g1", "2026-11-03 05:30:00+00:00")], 30, 1) == []
