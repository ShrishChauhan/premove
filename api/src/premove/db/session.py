"""Database connection for one request."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine


async def get_db(request: Request) -> AsyncIterator[AsyncConnection]:
    """Yield a connection inside one transaction. It commits when the route returns.

    The `create_app` lifespan puts the engine on `app.state`. Tests replace this
    dependency with a connection whose transaction rolls back.
    """
    engine: AsyncEngine = request.app.state.db_engine
    async with engine.begin() as conn:
        yield conn


# scope="function" commits before the response goes out, so the browser's next
# request sees the rows. The default scope would commit after the response.
Db = Annotated[AsyncConnection, Depends(get_db, scope="function")]
