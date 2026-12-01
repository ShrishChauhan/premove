from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID

import httpx
import pytest
from conftest import sign_in
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.profile.training_settings import check_timezone, known_timezones, zone_links

pytestmark = pytest.mark.anyio

URL = "/training-settings"


def settings(**overrides: Any) -> dict[str, Any]:
    return {
        "cue_time": "19:30",
        "session_minutes": 10,
        "weekly_target": 4,
        "timezone": "Asia/Kolkata",
    } | overrides


async def user_timezone(db: AsyncConnection, user_id: UUID) -> str:
    result = await db.execute(text("SELECT timezone FROM users WHERE id = :id"), {"id": user_id})
    return str(result.scalar_one())


async def rows(db: AsyncConnection) -> int:
    return int((await db.execute(text("SELECT count(*) FROM training_settings"))).scalar_one())


async def test_get_before_setup_is_404(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    await sign_in(db, api)

    response = await api.get(URL)

    assert response.status_code == 404
    assert response.json() == {"detail": "Setup not done"}


async def test_put_then_get_returns_the_values(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    user_id = await sign_in(db, api)

    saved = await api.put(URL, json=settings())
    read = await api.get(URL)

    assert saved.status_code == 200
    assert saved.json() == settings()
    assert read.status_code == 200
    assert read.json() == settings()
    assert await user_timezone(db, user_id) == "Asia/Kolkata"


async def test_second_put_updates_in_place(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    user_id = await sign_in(db, api)
    await api.put(URL, json=settings())

    response = await api.put(
        URL,
        json=settings(
            cue_time="07:05", session_minutes=5, weekly_target=3, timezone="Europe/Berlin"
        ),
    )

    assert response.status_code == 200
    assert (await api.get(URL)).json() == {
        "cue_time": "07:05",
        "session_minutes": 5,
        "weekly_target": 3,
        "timezone": "Europe/Berlin",
    }
    assert await rows(db) == 1
    assert await user_timezone(db, user_id) == "Europe/Berlin"


@pytest.mark.parametrize(
    "overrides",
    [
        {"timezone": "Mars/Base"},
        {"timezone": "localtime"},
        {"timezone": "Factory"},
        {"timezone": "posixrules"},
        {"timezone": ""},
        {"timezone": "../etc/passwd"},
        {"session_minutes": 7},
        {"weekly_target": 0},
        {"weekly_target": 8},
        {"cue_time": "25:00"},
        {"cue_time": "7:30"},
        # The API takes HH:MM only. Seconds are refused, not rounded.
        {"cue_time": "07:30:15"},
        {"extra": True},
    ],
    ids=lambda overrides: next(iter(overrides)) + "=" + repr(next(iter(overrides.values()))),
)
async def test_bad_values_are_422(
    db: AsyncConnection, api: httpx.AsyncClient, overrides: dict[str, Any]
) -> None:
    await sign_in(db, api)

    response = await api.put(URL, json=settings(**overrides))

    assert response.status_code == 422
    assert await rows(db) == 0


async def test_missing_field_is_422(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    await sign_in(db, api)
    body = settings()
    del body["weekly_target"]

    response = await api.put(URL, json=body)

    assert response.status_code == 422


async def test_a_put_changes_only_the_callers_row(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in(db, api, "Magnus")
    await api.put(URL, json=settings(weekly_target=5))
    await sign_in(db, api, "Hikaru")

    await api.put(URL, json=settings(weekly_target=3, timezone="America/New_York"))
    hikaru = (await api.get(URL)).json()

    magnus = await db.execute(
        text(
            "SELECT s.weekly_target, u.timezone FROM training_settings s"
            " JOIN users u ON u.id = s.user_id WHERE u.display_name = 'Magnus'"
        )
    )
    assert magnus.one() == (5, "Asia/Kolkata")
    assert hikaru["weekly_target"] == 3
    assert await rows(db) == 2


async def test_signed_out_is_401(api: httpx.AsyncClient) -> None:
    assert (await api.get(URL)).status_code == 401
    assert (await api.put(URL, json=settings())).status_code == 401


async def test_body_without_content_length_is_refused(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in(db, api)

    async def chunks() -> AsyncIterator[bytes]:
        yield b'{"cue_time": '
        yield b'"19:30"}'

    response = await api.put(URL, content=chunks(), headers={"Content-Type": "application/json"})

    assert response.status_code == 411


# Canonical zones: Postgres 18 images lack the legacy alias names, so the API stores
# the zone each alias links to.


@pytest.mark.parametrize(
    ("alias", "zone"),
    [
        ("Asia/Calcutta", "Asia/Kolkata"),
        ("US/Eastern", "America/New_York"),
        ("UTC", "Etc/UTC"),
        ("PST8PDT", "America/Los_Angeles"),
    ],
)
def test_an_alias_maps_to_its_canonical_zone(alias: str, zone: str) -> None:
    assert check_timezone(alias) == zone


def test_a_canonical_zone_comes_back_unchanged() -> None:
    assert check_timezone("Europe/Berlin") == "Europe/Berlin"


@pytest.mark.parametrize("name", ["localtime", "Mars/Olympus"])
def test_an_unknown_name_still_raises(name: str) -> None:
    with pytest.raises(ValueError, match="unknown timezone"):
        check_timezone(name)


def test_every_link_target_is_a_known_zone_and_not_a_link() -> None:
    links = zone_links()

    assert set(links.values()) <= known_timezones()
    assert not set(links.values()) & set(links)


def test_links_and_targets_cover_the_known_zones() -> None:
    links = zone_links()

    # Guards a format change in tzdata.zi: every accepted name is a link or a zone.
    zones = known_timezones() - set(links)
    assert set(links) | zones == known_timezones()
    assert set(links.values()) <= zones
    assert len(links) > 200


async def test_put_with_an_alias_stores_the_canonical_zone(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    user_id = await sign_in(db, api)

    response = await api.put(URL, json=settings(timezone="Asia/Calcutta"))

    assert response.status_code == 200
    assert response.json()["timezone"] == "Asia/Kolkata"
    assert (await api.get(URL)).json()["timezone"] == "Asia/Kolkata"
    assert await user_timezone(db, user_id) == "Asia/Kolkata"


async def test_a_new_user_gets_etc_utc(db: AsyncConnection) -> None:
    result = await db.execute(
        text("INSERT INTO users (display_name) VALUES ('Fabiano') RETURNING timezone")
    )

    assert result.scalar_one() == "Etc/UTC"
