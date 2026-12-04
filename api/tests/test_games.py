import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from conftest import sign_in
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.games.schemas import ENGINE_SHA256, AnalysisUpload

pytestmark = pytest.mark.anyio

PLAYED_AT = datetime(2026, 11, 22, 10, 0, tzinfo=UTC)


def export_line(game_id: str) -> str:
    """A short real-shaped export line with clocks. The routes return or replay it as stored.

    3+2 blitz. The first clock is a few centiseconds over the initial time, as Lichess stores it.
    """
    return (
        f'{{"id":"{game_id}","variant":"standard","speed":"blitz","status":"mate",'
        '"moves":"e4 e5 Qh5 Nc6 Bc4 Nf6 Qxf7#","winner":"white",'
        '"clock":{"initial":180,"increment":2,"totalTime":260},'
        '"clocks":[18003,18003,17800,17900,17500,17600,17300]}'
    )


async def account_of(db: AsyncConnection, user_id: UUID) -> UUID:
    result = await db.execute(
        text("SELECT id FROM linked_accounts WHERE user_id = :user_id"), {"user_id": user_id}
    )
    account_id: UUID = result.scalar_one()
    return account_id


async def add_game(
    db: AsyncConnection,
    account_id: UUID,
    game_id: str,
    *,
    hours_ago: int = 0,
    analyzed: bool = False,
    with_export: bool = True,
) -> UUID:
    """Store one game and its export line. Return our game id."""
    key = f"lichess/{game_id}"
    if with_export:
        await db.execute(
            text("INSERT INTO game_exports (key, body) VALUES (:key, :body)"),
            {"key": key, "body": export_line(game_id)},
        )
    result = await db.execute(
        text(
            "INSERT INTO games (linked_account_id, provider_game_id, played_at, speed, color,"
            " result, game_key, analyzed_at, engine_sha256)"
            " VALUES (:account_id, :game_id, :played_at, 'blitz', 'white', 'win', :key,"
            " :analyzed_at, :engine)"
            " RETURNING id"
        ),
        {
            "account_id": account_id,
            "game_id": game_id,
            "played_at": PLAYED_AT - timedelta(hours=hours_ago),
            "key": key,
            "analyzed_at": PLAYED_AT if analyzed else None,
            "engine": "ab" if analyzed else None,
        },
    )
    our_id: UUID = result.scalar_one()
    return our_id


async def test_pending_needs_sign_in(api: httpx.AsyncClient) -> None:
    response = await api.get("/games/pending")

    assert response.status_code == 401


async def test_pending_lists_own_unanalyzed_games_newest_first(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    other = await account_of(db, await sign_in(db, api, "Hikaru"))
    await add_game(db, other, "hikaru01")
    account = await account_of(db, await sign_in(db, api, "Magnus"))
    older = await add_game(db, account, "older001", hours_ago=2)
    newer = await add_game(db, account, "newer001", hours_ago=1)
    await add_game(db, account, "done0001", analyzed=True)

    response = await api.get("/games/pending")

    assert response.status_code == 200
    assert response.json() == [
        {
            "id": str(newer),
            "color": "white",
            "played_at": "2026-11-22T09:00:00Z",
            "provider": "lichess",
            "export": export_line("newer001"),
        },
        {
            "id": str(older),
            "color": "white",
            "played_at": "2026-11-22T08:00:00Z",
            "provider": "lichess",
            "export": export_line("older001"),
        },
    ]


async def test_pending_respects_limit(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    account = await account_of(db, await sign_in(db, api))
    for hours in range(3):
        await add_game(db, account, f"game000{hours}", hours_ago=hours)

    response = await api.get("/games/pending", params={"limit": 2})

    assert [game["export"] for game in response.json()] == [
        export_line("game0000"),
        export_line("game0001"),
    ]


async def test_pending_defaults_to_ten_games(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    account = await account_of(db, await sign_in(db, api))
    for hours in range(11):
        await add_game(db, account, f"game{hours:04d}", hours_ago=hours)

    response = await api.get("/games/pending")

    assert len(response.json()) == 10


async def test_pending_is_empty_without_games(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    await sign_in(db, api)

    response = await api.get("/games/pending")

    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.parametrize("limit", [0, 21])
async def test_pending_rejects_limit_out_of_range(
    db: AsyncConnection, api: httpx.AsyncClient, limit: int
) -> None:
    await sign_in(db, api)

    response = await api.get("/games/pending", params={"limit": limit})

    assert response.status_code == 422


async def test_pending_skips_game_without_export(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    account = await account_of(db, await sign_in(db, api))
    await add_game(db, account, "lost0001", with_export=False)
    kept = await add_game(db, account, "kept0001", hours_ago=1)

    response = await api.get("/games/pending")

    assert response.status_code == 200
    assert [game["id"] for game in response.json()] == [str(kept)]


# Upload: POST /games/{id}/analysis. The user plays White in the fixture game.
ENGINE_JSON = Path(__file__).parents[2] / "web" / "lib" / "engine" / "engine.json"
WHITE_PLIES = (0, 2, 4, 6)
# The best move the browser's engine found before each White move. All are legal there.
BEST_MOVES = {0: "e2e4", 2: "g1f3", 4: "f1c4", 6: "h5f7"}


def uploaded_move(ply: int, **changes: Any) -> dict[str, Any]:
    """One move as the browser sends it. 0-based ply, evals from White's view."""
    mating = ply == 6
    move: dict[str, Any] = {
        "ply": ply,
        "eval_after": {"kind": "mate", "mate": 0} if mating else {"kind": "cp", "cp": 30},
        "lines": [
            {"eval": {"kind": "cp", "cp": 40}, "pv": [BEST_MOVES.get(ply, "e2e4"), "e7e5"]},
            {"eval": {"kind": "mate", "mate": -3}, "pv": ["a2a3"]},
        ],
        "facts": {
            "drop": 1.5,
            "error_class": "good",
            "missed_mate": False,
            "phase": "opening",
            "center": "open",
            "motifs": [],
        },
    }
    move.update(changes)
    return move


def upload_body(moves: list[dict[str, Any]] | None = None, **search: Any) -> dict[str, Any]:
    """A valid upload of the four White moves, unless the caller changes it."""
    return {
        "search": {"nodes": 10000, "multipv": 2, "engine_sha256": ENGINE_SHA256, **search},
        "moves": [uploaded_move(ply) for ply in WHITE_PLIES] if moves is None else moves,
    }


async def stored_rows(db: AsyncConnection, game: UUID) -> list[dict[str, Any]]:
    result = await db.execute(
        text(
            "SELECT ply, epd, move_uci, best_move_uci, eval_cp, mate, clock_ms, think_ms,"
            " classification, tags, lines FROM move_analysis WHERE game_id = :game ORDER BY ply"
        ),
        {"game": game},
    )
    return [dict(row) for row in result.mappings()]


async def analysis_state(db: AsyncConnection, game: UUID) -> tuple[datetime | None, str | None]:
    result = await db.execute(
        text("SELECT analyzed_at, engine_sha256 FROM games WHERE id = :game"), {"game": game}
    )
    analyzed_at, engine = result.one()
    return analyzed_at, engine


async def own_game(db: AsyncConnection, api: httpx.AsyncClient) -> UUID:
    return await add_game(db, await account_of(db, await sign_in(db, api)), "upload01")


def test_engine_hash_matches_web_engine_file() -> None:
    assert json.loads(ENGINE_JSON.read_text(encoding="utf-8"))["sha256"] == ENGINE_SHA256


async def test_upload_stores_moves_from_the_server_replay(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    game = await own_game(db, api)

    response = await api.post(f"/games/{game}/analysis", json=upload_body())

    assert response.status_code == 201
    assert response.json() == {"game_id": str(game), "stored": True, "moves": 4}
    rows = await stored_rows(db, game)
    assert [(row["ply"], row["epd"], row["move_uci"], row["best_move_uci"]) for row in rows] == [
        (1, "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq -", "e2e4", "e2e4"),
        (3, "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq -", "d1h5", "g1f3"),
        (5, "r1bqkbnr/pppp1ppp/2n5/4p2Q/4P3/8/PPPP1PPP/RNB1KBNR w KQkq -", "f1c4", "f1c4"),
        (7, "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq -", "h5f7", "h5f7"),
    ]
    # Clock after the move, and time spent: clock before plus increment minus clock after.
    assert [(row["clock_ms"], row["think_ms"]) for row in rows] == [
        (180030, 0),
        (178000, 4030),
        (175000, 5000),
        (173000, 4000),
    ]
    assert rows[0]["eval_cp"] == 30
    assert rows[0]["mate"] is None
    assert rows[0]["classification"] == "good"
    assert rows[0]["tags"] == ["phase:opening", "center:open"]
    assert rows[0]["lines"] == uploaded_move(0)["lines"]
    analyzed_at, engine = await analysis_state(db, game)
    assert analyzed_at is not None
    assert engine == ENGINE_SHA256
    assert (await api.get("/games/pending")).json() == []


async def test_upload_stores_mate_zero_after_a_mating_move(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    game = await own_game(db, api)

    await api.post(f"/games/{game}/analysis", json=upload_body([uploaded_move(6)]))

    rows = await stored_rows(db, game)
    assert [(row["ply"], row["eval_cp"], row["mate"]) for row in rows] == [(7, None, 0)]


async def test_upload_accepts_a_negative_drop(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    # The played move can score above the shallow best line, so the drop goes below 0.
    game = await own_game(db, api)
    facts = uploaded_move(2)["facts"] | {"drop": -2.58}

    response = await api.post(
        f"/games/{game}/analysis", json=upload_body([uploaded_move(2, facts=facts)])
    )

    assert response.status_code == 201
    assert len(await stored_rows(db, game)) == 1


async def test_upload_stores_every_fact_as_a_tag(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    game = await own_game(db, api)
    facts = {
        "drop": 40.0,
        "error_class": "blunder",
        "missed_mate": True,
        "phase": "middlegame",
        "center": "closed",
        "motifs": ["hangs-piece", "missed-capture"],
        "clock_bucket": "under-30s",
        "criticality": "critical",
        "time_use": "rushed-critical",
    }

    await api.post(f"/games/{game}/analysis", json=upload_body([uploaded_move(2, facts=facts)]))

    rows = await stored_rows(db, game)
    assert rows[0]["classification"] == "blunder"
    assert rows[0]["tags"] == [
        "phase:middlegame",
        "center:closed",
        "clock:under-30s",
        "criticality:critical",
        "time:rushed-critical",
        "motif:hangs-piece",
        "motif:missed-capture",
        "missed-mate",
    ]


async def test_upload_twice_stores_once(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    game = await own_game(db, api)
    await api.post(f"/games/{game}/analysis", json=upload_body())

    response = await api.post(f"/games/{game}/analysis", json=upload_body([uploaded_move(0)]))

    assert response.status_code == 200
    assert response.json() == {"game_id": str(game), "stored": False, "moves": 0}
    assert len(await stored_rows(db, game)) == 4


def test_upload_body_accepts_no_moves() -> None:
    # A game that ends before the middlegame has no user moves to analyze.
    assert AnalysisUpload.model_validate(upload_body([])).moves == []


async def test_upload_without_moves_marks_game_analyzed(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    game = await own_game(db, api)

    response = await api.post(f"/games/{game}/analysis", json=upload_body([]))

    assert response.status_code == 201
    assert response.json() == {"game_id": str(game), "stored": True, "moves": 0}
    assert await stored_rows(db, game) == []
    analyzed_at, engine = await analysis_state(db, game)
    assert analyzed_at is not None
    assert engine == ENGINE_SHA256
    assert (await api.get("/games/pending")).json() == []


async def test_upload_needs_sign_in(api: httpx.AsyncClient) -> None:
    response = await api.post(f"/games/{uuid4()}/analysis", json=upload_body())

    assert response.status_code == 401


async def test_upload_to_another_users_game_is_not_found(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    game = await add_game(db, await account_of(db, await sign_in(db, api, "Hikaru")), "hikaru01")
    await sign_in(db, api, "Magnus")

    response = await api.post(f"/games/{game}/analysis", json=upload_body())

    assert response.status_code == 404
    assert await stored_rows(db, game) == []


async def test_upload_to_unknown_game_is_not_found(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in(db, api)

    response = await api.post(f"/games/{uuid4()}/analysis", json=upload_body())

    assert response.status_code == 404


@pytest.mark.parametrize("search", [{"nodes": 20000}, {"multipv": 1}, {"engine_sha256": "0" * 64}])
async def test_upload_rejects_other_search_settings(
    db: AsyncConnection, api: httpx.AsyncClient, search: dict[str, Any]
) -> None:
    game = await own_game(db, api)

    response = await api.post(f"/games/{game}/analysis", json=upload_body(**search))

    assert response.status_code == 422
    assert await stored_rows(db, game) == []


@pytest.mark.parametrize(
    "moves",
    [
        pytest.param([uploaded_move(0), uploaded_move(1)], id="opponent-ply"),
        pytest.param([uploaded_move(8)], id="past-the-end"),
        pytest.param([uploaded_move(0), uploaded_move(0)], id="repeated"),
        pytest.param(
            [uploaded_move(0, lines=[{"eval": {"kind": "cp", "cp": 0}, "pv": ["e7e5"]}])],
            id="illegal-line",
        ),
    ],
)
async def test_upload_rejects_moves_the_replay_does_not_allow(
    db: AsyncConnection, api: httpx.AsyncClient, moves: list[dict[str, Any]]
) -> None:
    game = await own_game(db, api)

    response = await api.post(f"/games/{game}/analysis", json=upload_body(moves))

    assert response.status_code == 422
    assert await stored_rows(db, game) == []
    assert await analysis_state(db, game) == (None, None)


async def test_upload_to_game_without_export_conflicts(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    account = await account_of(db, await sign_in(db, api))
    game = await add_game(db, account, "lost0001", with_export=False)

    response = await api.post(f"/games/{game}/analysis", json=upload_body())

    assert response.status_code == 409
    assert await stored_rows(db, game) == []
    assert await analysis_state(db, game) == (None, None)


async def test_upload_refuses_a_large_body(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    game = await own_game(db, api)

    response = await api.post(
        f"/games/{game}/analysis",
        content="x" * (600 * 1024),
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 413


async def test_upload_needs_a_content_length(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    game = await own_game(db, api)

    async def chunks() -> AsyncIterator[bytes]:
        yield b"{}"

    response = await api.post(
        f"/games/{game}/analysis", content=chunks(), headers={"Content-Type": "application/json"}
    )

    assert response.status_code == 411
