"""`GET /games/strips` and `POST /games/{game_id}/open` (design row D22), against Postgres."""

import json
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID

import httpx
import pytest
from conftest import APP_URL, sign_in
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection
from test_focus_receipt import QUIET, THREAT
from test_games import account_of
from test_session_store import insert_game, insert_move
from test_session_week import add_session

from premove.games import seam_store, strips
from premove.games.seams import SeamArm

pytestmark = pytest.mark.anyio

APP_ORIGIN = {"Origin": APP_URL}
NOW = datetime.now(UTC).replace(microsecond=0)
OLD = NOW - timedelta(days=40)
FIRST_SESSION = NOW - timedelta(days=20)
NEW = NOW - timedelta(days=10)
MISSED_TEXT = "Move 14. After Ng5, your knight on g5 was loose."


async def game(
    db: AsyncConnection,
    user_id: UUID,
    played_at: datetime,
    *,
    epd: str,
    move: str,
    grade: str,
    rated: bool,
) -> UUID:
    """One analyzed game with one owner move at ply 27 and its stored export line."""
    game_id = await insert_game(db, await account_of(db, user_id), played_at)
    await insert_move(db, game_id, 27, epd=epd, move=move, classification=grade)
    await db.execute(
        text(
            "INSERT INTO game_exports (key, body) SELECT game_key, :body FROM games WHERE id = :id"
        ),
        {"id": game_id, "body": json.dumps({"id": "g", "rated": rated})},
    )
    return game_id


async def not_yet(db: AsyncConnection, user_id: UUID, played_at: datetime = OLD) -> UUID:
    """Ng5 walks onto the h6 pawn's attack in a mistake: a Not yet knight."""
    return await game(db, user_id, played_at, epd=QUIET, move="f3g5", grade="mistake", rated=False)


async def held(
    db: AsyncConnection, user_id: UUID, played_at: datetime = NEW, *, rated: bool = True
) -> UUID:
    """The threatened knight on f3 steps to d4: a Held knight."""
    return await game(db, user_id, played_at, epd=THREAT, move="f3d4", grade="good", rated=rated)


async def trained(db: AsyncConnection, user_id: UUID) -> None:
    await add_session(db, user_id, FIRST_SESSION, FIRST_SESSION.date())


def use_arm(monkeypatch: pytest.MonkeyPatch, arm: SeamArm) -> None:
    monkeypatch.setattr(strips, "seam_arm", lambda _: arm)


async def events(db: AsyncConnection, user_id: UUID, name: str) -> list[dict[str, Any]]:
    rows = await db.execute(
        text("SELECT props FROM events WHERE user_id = :u AND name = :n ORDER BY created_at"),
        {"u": user_id, "n": name},
    )
    return [row.props for row in rows]


async def seam_rows(db: AsyncConnection, user_id: UUID) -> int:
    count: int = (
        await db.execute(text("SELECT count(*) FROM game_seams WHERE user_id = :u"), {"u": user_id})
    ).scalar_one()
    return count


def tiles(body: dict[str, Any], game_id: UUID) -> list[dict[str, Any]]:
    (strip,) = [g for g in body["games"] if g["id"] == str(game_id)]
    found: list[dict[str, Any]] = strip["tiles"]
    return found


async def test_strips_need_sign_in(api: httpx.AsyncClient) -> None:
    assert (await api.get("/games/strips")).status_code == 401


async def test_a_rated_held_after_training_mends_the_old_tile(
    db: AsyncConnection, api: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_arm(monkeypatch, "seams")
    user_id = await sign_in(db, api)
    await trained(db, user_id)
    old = await not_yet(db, user_id)
    new = await held(db, user_id)

    body = (await api.get("/games/strips")).json()

    assert body["shown"] is True
    assert [g["id"] for g in body["games"]] == [str(new), str(old)]
    (seam,) = body["seams"]
    assert tiles(body, old) == [{"ply": 27, "move_number": 14, "san": "Ng5", "seam": seam["id"]}]
    assert tiles(body, new)[0]["seam"] is None
    assert seam["piece"] == "knight"
    assert (seam["missed"]["game_id"], seam["missed"]["text"]) == (str(old), MISSED_TEXT)
    assert (seam["held"]["game_id"], seam["held"]["move_uci"]) == (str(new), "f3d4")
    assert seam["held"]["fen"] == "4k3/8/8/8/3Np3/8/8/4K3 b - - 1 1"


async def test_a_casual_held_makes_no_seam(
    db: AsyncConnection, api: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_arm(monkeypatch, "seams")
    user_id = await sign_in(db, api)
    await trained(db, user_id)
    old = await not_yet(db, user_id)
    await held(db, user_id, rated=False)

    body = (await api.get("/games/strips")).json()

    assert body["seams"] == []
    assert tiles(body, old)[0]["seam"] is None
    assert await seam_rows(db, user_id) == 0


async def test_no_completed_session_makes_no_seam(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    user_id = await sign_in(db, api)
    await not_yet(db, user_id)
    await held(db, user_id)

    await api.get("/games/strips")

    assert await seam_rows(db, user_id) == 0


async def test_the_plain_arm_stores_the_seam_but_sees_plain_tiles(
    db: AsyncConnection, api: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_arm(monkeypatch, "plain")
    user_id = await sign_in(db, api)
    await trained(db, user_id)
    old = await not_yet(db, user_id)
    await held(db, user_id)

    body = (await api.get("/games/strips")).json()

    assert (body["shown"], body["seams"]) == (False, [])
    assert tiles(body, old)[0]["seam"] is None
    assert await seam_rows(db, user_id) == 1


async def test_the_plain_arm_sees_seams_after_four_weeks(
    db: AsyncConnection, api: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_arm(monkeypatch, "plain")
    user_id = await sign_in(db, api)
    await trained(db, user_id)
    old = await not_yet(db, user_id)
    await held(db, user_id)
    first = (NOW - timedelta(days=30)).date()
    await db.execute(
        text("INSERT INTO events (user_id, name, props) VALUES (:u, 'games_listed', :p)"),
        {"u": user_id, "p": json.dumps({"day": first.isoformat(), "arm": "plain"})},
    )

    body = (await api.get("/games/strips")).json()

    assert body["shown"] is True
    assert tiles(body, old)[0]["seam"] == body["seams"][0]["id"]


async def test_a_seam_stays_after_its_games_leave_the_window(
    db: AsyncConnection, api: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_arm(monkeypatch, "seams")
    user_id = await sign_in(db, api)
    await trained(db, user_id)
    old = await not_yet(db, user_id)
    await held(db, user_id)
    await api.get("/games/strips")
    # Newer games push both moments out of the read windows.
    monkeypatch.setattr(seam_store, "CRACK_GAMES", 1)
    monkeypatch.setattr(seam_store, "MEND_GAMES", 1)
    for days in (5, 4):
        await game(
            db,
            user_id,
            NOW - timedelta(days=days),
            epd=QUIET,
            move="e1d1",
            grade="good",
            rated=True,
        )

    body = (await api.get("/games/strips")).json()

    assert tiles(body, old)[0]["seam"] == body["seams"][0]["id"]
    assert await seam_rows(db, user_id) == 1


async def test_one_held_mends_one_not_yet_once(
    db: AsyncConnection, api: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_arm(monkeypatch, "seams")
    user_id = await sign_in(db, api)
    await trained(db, user_id)
    oldest = await not_yet(db, user_id, OLD - timedelta(days=3))
    old = await not_yet(db, user_id)
    await held(db, user_id)

    await api.get("/games/strips")
    body = (await api.get("/games/strips")).json()

    assert [s["missed"]["game_id"] for s in body["seams"]] == [str(oldest)]
    assert tiles(body, old)[0]["seam"] is None
    assert await seam_rows(db, user_id) == 1


async def test_the_list_logs_once_a_day(
    db: AsyncConnection, api: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_arm(monkeypatch, "plain")
    user_id = await sign_in(db, api)
    await trained(db, user_id)
    await not_yet(db, user_id)
    await held(db, user_id)

    await api.get("/games/strips")
    await api.get("/games/strips")
    await api.get("/games/strips", params={"before": NEW.isoformat()})

    (props,) = await events(db, user_id, "games_listed")
    assert {k: props[k] for k in ("arm", "shown", "games", "seams")} == {
        "arm": "plain",
        "shown": False,
        "games": 2,
        "seams": 1,
    }
    date.fromisoformat(props["day"])


async def test_before_pages_to_older_games(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    user_id = await sign_in(db, api)
    old = await not_yet(db, user_id)
    await held(db, user_id)

    body = (await api.get("/games/strips", params={"before": NEW.isoformat()})).json()

    assert [g["id"] for g in body["games"]] == [str(old)]


async def test_open_logs_the_game_age(
    db: AsyncConnection, api: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_arm(monkeypatch, "seams")
    user_id = await sign_in(db, api)
    await trained(db, user_id)
    old = await not_yet(db, user_id)
    await held(db, user_id)
    await api.get("/games/strips")

    response = await api.post(f"/games/{old}/open", headers=APP_ORIGIN)

    assert response.status_code == 204
    (props,) = await events(db, user_id, "game_opened")
    assert (props["arm"], props["shown"], props["seams"]) == ("seams", True, 1)
    assert 39 <= props["age_days"] <= 41


async def test_open_refuses_another_users_game(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    other = await sign_in(db, api, "Hikaru")
    theirs = await not_yet(db, other)
    user_id = await sign_in(db, api)

    response = await api.post(f"/games/{theirs}/open", headers=APP_ORIGIN)

    assert response.status_code == 404
    assert await events(db, user_id, "game_opened") == []
    assert await events(db, other, "game_opened") == []


async def test_another_users_seams_stay_hidden(
    db: AsyncConnection, api: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_arm(monkeypatch, "seams")
    other = await sign_in(db, api, "Hikaru")
    await trained(db, other)
    await not_yet(db, other)
    await held(db, other)
    await sign_in(db, api)

    body = (await api.get("/games/strips")).json()

    assert body == {"shown": True, "games": [], "seams": [], "review": None}
