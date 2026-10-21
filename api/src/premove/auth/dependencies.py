"""Auth dependencies that protect module routers."""

from typing import Annotated, NoReturn

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

# auto_error=False lets require_user build every 401 itself.
bearer = HTTPBearer(auto_error=False)


async def require_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> NoReturn:
    """Reject the request until sign-in exists.

    Sign-in does not exist yet, so no token can be valid. The sign-in session
    replaces this body and returns the user.

    Raises:
        HTTPException: Always, with status 401.
    """
    detail = "Not authenticated" if credentials is None else "Invalid token"
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )
