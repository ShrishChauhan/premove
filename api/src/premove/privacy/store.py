"""Account deletion and data export queries, on the caller's connection."""

from typing import Any
from uuid import UUID

from fastapi.encoders import jsonable_encoder
from sqlalchemy import ARRAY, Text, any_, bindparam, delete, exists, select
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.db.models import AuthToken, Game, GameExport, User
from premove.privacy.tables import EXPORT_LEAVES_OUT, SECRET_COLUMNS, USER_TABLES


async def delete_user(db: AsyncConnection, user_id: UUID) -> None:
    """Delete the user and every user row, in the caller's transaction.

    The game keys are read first, because the user delete cascades to `games`, the only rows
    that name them. Raw game lines that another user's game still names stay.
    """
    email = await db.scalar(select(User.email).where(User.id == user_id))
    games = USER_TABLES["games"](user_id).subquery()
    keys = list((await db.execute(select(games.c.game_key))).scalars())
    # The foreign keys cascade to every other user table.
    await db.execute(delete(User).where(User.id == user_id))
    if email is not None:
        await db.execute(delete(AuthToken).where(AuthToken.email == email))
    if keys:
        # One array parameter, so a long game list stays within the bind limit.
        key_list = bindparam("keys", keys, type_=ARRAY(Text))
        still_used = exists().where(Game.game_key == GameExport.key)
        await db.execute(delete(GameExport).where(GameExport.key == any_(key_list), ~still_used))


async def export_user(db: AsyncConnection, user_id: UUID) -> dict[str, list[dict[str, Any]]]:
    """Return the user's rows by table, ready for JSON.

    Leaves out `EXPORT_LEAVES_OUT` tables and `SECRET_COLUMNS`.
    """
    export: dict[str, list[dict[str, Any]]] = {}
    for table, owned in USER_TABLES.items():
        if table in EXPORT_LEAVES_OUT:
            continue
        secret = SECRET_COLUMNS.get(table, frozenset())
        rows = (await db.execute(owned(user_id))).mappings()
        export[table] = [
            {column: value for column, value in row.items() if column not in secret} for row in rows
        ]
    encoded: dict[str, list[dict[str, Any]]] = jsonable_encoder(export)
    return encoded
