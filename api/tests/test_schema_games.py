from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

pytestmark = pytest.mark.anyio

# Position after 1. e4, without move counters.
EPD = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq -"


async def insert_account(db: AsyncConnection, provider_user_id: str = "magnus") -> UUID:
    # A user with one linked Lichess account. Returns the linked account id.
    result = await db.execute(
        text(
            "WITH u AS (INSERT INTO users DEFAULT VALUES RETURNING id)"
            " INSERT INTO linked_accounts (user_id, provider, provider_user_id, username)"
            " SELECT id, 'lichess', :provider_user_id, :provider_user_id FROM u RETURNING id"
        ),
        {"provider_user_id": provider_user_id},
    )
    account_id: UUID = result.scalar_one()
    return account_id


async def insert_game(db: AsyncConnection, linked_account_id: UUID, **overrides: Any) -> UUID:
    row = {
        "linked_account_id": linked_account_id,
        "provider_game_id": "abcd1234",
        "played_at": datetime.now(UTC),
        "speed": "rapid",
        "color": "white",
        "result": "win",
        "game_key": "lichess/abcd1234",
    } | overrides
    result = await db.execute(
        text(
            "INSERT INTO games"
            " (linked_account_id, provider_game_id, played_at, speed, color, result, game_key)"
            " VALUES (:linked_account_id, :provider_game_id, :played_at, :speed, :color,"
            " :result, :game_key) RETURNING id"
        ),
        row,
    )
    game_id: UUID = result.scalar_one()
    return game_id


async def insert_move(db: AsyncConnection, game_id: UUID, **overrides: Any) -> None:
    row = {
        "game_id": game_id,
        "ply": 1,
        "epd": EPD,
        "move_uci": "e7e5",
        "best_move_uci": "c7c5",
        "eval_cp": 30,
        "mate": None,
        "clock_ms": 600_000,
        "think_ms": 2_000,
        "classification": "good",
        "lines": "[]",
    } | overrides
    await db.execute(
        text(
            "INSERT INTO move_analysis (game_id, ply, epd, move_uci, best_move_uci, eval_cp,"
            " mate, clock_ms, think_ms, classification, lines)"
            " VALUES (:game_id, :ply, :epd, :move_uci, :best_move_uci, :eval_cp, :mate,"
            " :clock_ms, :think_ms, :classification, CAST(:lines AS jsonb))"
        ),
        row,
    )


async def insert_eval(db: AsyncConnection, **overrides: Any) -> None:
    row = {
        "epd": EPD,
        "depth": 20,
        "eval_cp": 30,
        "mate": None,
        "best_move_uci": "c7c5",
        "source": "lichess",
    } | overrides
    await db.execute(
        text(
            "INSERT INTO eval_cache (epd, depth, eval_cp, mate, best_move_uci, source)"
            " VALUES (:epd, :depth, :eval_cp, :mate, :best_move_uci, :source)"
        ),
        row,
    )


async def insert_item(db: AsyncConnection, **overrides: Any) -> None:
    row = {
        "source": "lichess_puzzle",
        "epd": EPD,
        "solution_uci": ["d8h4", "g2g3"],
        "origin_game_id": None,
    } | overrides
    await db.execute(
        text(
            "INSERT INTO items (source, epd, solution_uci, origin_game_id)"
            " VALUES (:source, :epd, :solution_uci, :origin_game_id)"
        ),
        row,
    )


async def test_game_unique_per_account_and_game_id(db: AsyncConnection) -> None:
    account_id = await insert_account(db)
    await insert_game(db, account_id)

    with pytest.raises(IntegrityError, match="uq_games_linked_account_id_provider_game_id"):
        await insert_game(db, account_id)


async def test_two_accounts_can_store_the_same_game(db: AsyncConnection) -> None:
    first = await insert_game(db, await insert_account(db, "magnus"))
    second = await insert_game(db, await insert_account(db, "hikaru"), color="black", result="loss")

    assert first != second


@pytest.mark.parametrize(
    ("column", "value"), [("speed", "hyperbullet"), ("color", "red"), ("result", "aborted")]
)
async def test_game_fields_reject_unknown(db: AsyncConnection, column: str, value: str) -> None:
    account_id = await insert_account(db)

    with pytest.raises(IntegrityError, match=f"ck_games_{column}_known"):
        await insert_game(db, account_id, **{column: value})


async def test_game_starts_without_analysis(db: AsyncConnection) -> None:
    game_id = await insert_game(db, await insert_account(db))

    result = await db.execute(
        text("SELECT analyzed_at, engine_sha256 FROM games WHERE id = :id"), {"id": game_id}
    )
    assert result.one() == (None, None)


@pytest.mark.parametrize("column", ["analyzed_at", "engine_sha256"])
async def test_game_analysis_sets_time_and_engine_together(
    db: AsyncConnection, column: str
) -> None:
    game_id = await insert_game(db, await insert_account(db))
    await db.execute(
        text("UPDATE games SET analyzed_at = now(), engine_sha256 = 'ab' WHERE id = :id"),
        {"id": game_id},
    )

    with pytest.raises(IntegrityError, match="ck_games_analysis_complete"):
        await db.execute(text(f"UPDATE games SET {column} = NULL WHERE id = :id"), {"id": game_id})


async def test_move_analysis_accepts_promotion_move(db: AsyncConnection) -> None:
    game_id = await insert_game(db, await insert_account(db))

    await insert_move(db, game_id, move_uci="e7e8q", best_move_uci="e7e8n")


async def test_move_analysis_accepts_checkmate_final_move(db: AsyncConnection) -> None:
    # After a mating move there is no centipawn eval, so mate is 0.
    game_id = await insert_game(db, await insert_account(db))
    await insert_move(db, game_id, eval_cp=None, mate=0)

    result = await db.execute(
        text("SELECT eval_cp, mate FROM move_analysis WHERE game_id = :id"), {"id": game_id}
    )
    assert result.one() == (None, 0)


async def test_move_analysis_ply_unique_per_game(db: AsyncConnection) -> None:
    game_id = await insert_game(db, await insert_account(db))
    await insert_move(db, game_id)

    with pytest.raises(IntegrityError, match="pk_move_analysis"):
        await insert_move(db, game_id)


async def test_move_analysis_ply_starts_at_one(db: AsyncConnection) -> None:
    game_id = await insert_game(db, await insert_account(db))

    with pytest.raises(IntegrityError, match="ck_move_analysis_ply_positive"):
        await insert_move(db, game_id, ply=0)


@pytest.mark.parametrize(("eval_cp", "mate"), [(30, 2), (None, None)])
async def test_move_analysis_needs_exactly_one_score(
    db: AsyncConnection, eval_cp: int | None, mate: int | None
) -> None:
    game_id = await insert_game(db, await insert_account(db))

    with pytest.raises(IntegrityError, match="ck_move_analysis_one_score"):
        await insert_move(db, game_id, eval_cp=eval_cp, mate=mate)


@pytest.mark.parametrize("column", ["move_uci", "best_move_uci"])
async def test_move_analysis_moves_must_be_uci(db: AsyncConnection, column: str) -> None:
    game_id = await insert_game(db, await insert_account(db))

    with pytest.raises(IntegrityError, match=f"ck_move_analysis_{column}_format"):
        await insert_move(db, game_id, **{column: "e4"})


async def test_move_analysis_classification_rejects_unknown(db: AsyncConnection) -> None:
    game_id = await insert_game(db, await insert_account(db))

    with pytest.raises(IntegrityError, match="ck_move_analysis_classification_known"):
        await insert_move(db, game_id, classification="brilliant")


@pytest.mark.parametrize(
    ("column", "constraint"),
    [("clock_ms", "clock_not_negative"), ("think_ms", "think_not_negative")],
)
async def test_move_analysis_times_not_negative(
    db: AsyncConnection, column: str, constraint: str
) -> None:
    game_id = await insert_game(db, await insert_account(db))

    with pytest.raises(IntegrityError, match=f"ck_move_analysis_{constraint}"):
        await insert_move(db, game_id, **{column: -1})


async def test_move_analysis_lines_must_be_an_array(db: AsyncConnection) -> None:
    game_id = await insert_game(db, await insert_account(db))

    with pytest.raises(IntegrityError, match="ck_move_analysis_lines_array"):
        await insert_move(db, game_id, lines='{"pv": []}')


async def test_move_analysis_tags_default_to_empty(db: AsyncConnection) -> None:
    game_id = await insert_game(db, await insert_account(db))
    await insert_move(db, game_id)

    result = await db.execute(
        text("SELECT tags FROM move_analysis WHERE game_id = :id"), {"id": game_id}
    )
    assert result.scalar_one() == []


async def test_eval_cache_epd_is_unique(db: AsyncConnection) -> None:
    await insert_eval(db)

    with pytest.raises(IntegrityError, match="pk_eval_cache"):
        await insert_eval(db)


@pytest.mark.parametrize(("eval_cp", "mate"), [(30, 2), (None, None)])
async def test_eval_cache_needs_exactly_one_score(
    db: AsyncConnection, eval_cp: int | None, mate: int | None
) -> None:
    with pytest.raises(IntegrityError, match="ck_eval_cache_one_score"):
        await insert_eval(db, eval_cp=eval_cp, mate=mate)


async def test_eval_cache_source_rejects_unknown(db: AsyncConnection) -> None:
    with pytest.raises(IntegrityError, match="ck_eval_cache_source_known"):
        await insert_eval(db, source="leela")


async def test_eval_cache_depth_must_be_positive(db: AsyncConnection) -> None:
    with pytest.raises(IntegrityError, match="ck_eval_cache_depth_positive"):
        await insert_eval(db, depth=0)


async def test_item_source_rejects_unknown(db: AsyncConnection) -> None:
    with pytest.raises(IntegrityError, match="ck_items_source_known"):
        await insert_item(db, source="book")


@pytest.mark.parametrize(
    ("source", "with_origin"), [("user_game", False), ("lichess_puzzle", True)]
)
async def test_item_origin_matches_source(
    db: AsyncConnection, source: str, with_origin: bool
) -> None:
    game_id = await insert_game(db, await insert_account(db))
    origin = game_id if with_origin else None

    with pytest.raises(IntegrityError, match="ck_items_origin_matches_source"):
        await insert_item(db, source=source, origin_game_id=origin)


@pytest.mark.parametrize("solution", [[], ["e4"]])
async def test_item_solution_must_be_uci_line(db: AsyncConnection, solution: list[str]) -> None:
    with pytest.raises(IntegrityError, match="ck_items_solution_uci_line"):
        await insert_item(db, solution_uci=solution)


async def test_deleting_user_deletes_games_analysis_and_items(db: AsyncConnection) -> None:
    game_id = await insert_game(db, await insert_account(db))
    await insert_move(db, game_id)
    await insert_item(db, source="user_game", origin_game_id=game_id)

    await db.execute(text("DELETE FROM users"))

    for table in ("games", "move_analysis", "items"):
        result = await db.execute(text(f"SELECT count(*) FROM {table}"))
        assert result.scalar_one() == 0, table


async def test_game_export_key_is_unique(db: AsyncConnection) -> None:
    insert = text("INSERT INTO game_exports (key, body) VALUES ('lichess/abcd1234', '{}')")
    await db.execute(insert)

    with pytest.raises(IntegrityError, match="pk_game_exports"):
        await db.execute(insert)


async def test_game_export_needs_body(db: AsyncConnection) -> None:
    with pytest.raises(IntegrityError, match="body"):
        await db.execute(text("INSERT INTO game_exports (key) VALUES ('lichess/abcd1234')"))
