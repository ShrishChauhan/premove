"""Storage for raw game export lines.

Postgres holds them until deploy. An R2 class with the same methods replaces
`PostgresGameStore` then, and callers keep using `GameStore`.
"""

from collections.abc import Mapping, Sequence
from typing import Protocol
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.db.models import GameExport


def game_key(provider: str, game_id: str, account_id: UUID) -> str:
    """Build the store key of a game for one linked account.

    The browser uploads export lines, so a line may be forged. With the account in the key,
    a forged line changes only its sender's copy. A game two of our users share is stored twice.
    Rows stored before Dec 2026 keep their shared key `{provider}/{game_id}` in `games.game_key`.
    """
    return f"{provider}/{account_id}/{game_id}"


class GameStore(Protocol):
    """Reads and writes raw export lines by key."""

    async def put_many(self, items: Mapping[str, str]) -> int:
        """Store each key and body that is not stored yet. Return how many were new."""
        ...

    async def get(self, key: str) -> str | None:
        """Return the body stored under the key, or None."""
        ...

    async def get_many(self, keys: Sequence[str]) -> dict[str, str]:
        """Return the stored bodies by key. Unknown keys are absent."""
        ...


class PostgresGameStore:
    """`GameStore` on the `game_exports` table, inside the caller's transaction."""

    def __init__(self, conn: AsyncConnection) -> None:
        """Use the caller's connection. The caller commits or rolls back."""
        self._conn = conn

    async def put_many(self, items: Mapping[str, str]) -> int:
        """Store new keys in one bulk insert. Return how many were new."""
        if not items:
            return 0
        # One bulk insert. A stored key keeps its first body.
        statement = (
            insert(GameExport)
            .values([{"key": key, "body": body} for key, body in items.items()])
            .on_conflict_do_nothing(index_elements=[GameExport.key])
            .returning(GameExport.key)
        )
        result = await self._conn.execute(statement)
        return len(result.all())

    async def get(self, key: str) -> str | None:
        """Return the body stored under the key, or None."""
        result = await self._conn.execute(select(GameExport.body).where(GameExport.key == key))
        body: str | None = result.scalar_one_or_none()
        return body

    async def get_many(self, keys: Sequence[str]) -> dict[str, str]:
        """Return the stored bodies by key in one query. Unknown keys are absent."""
        if not keys:
            return {}
        result = await self._conn.execute(
            select(GameExport.key, GameExport.body).where(GameExport.key.in_(keys))
        )
        return {key: body for key, body in result.tuples()}
