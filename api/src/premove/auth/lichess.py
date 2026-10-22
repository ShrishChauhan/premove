"""The Lichess calls that sign-in needs: token exchange, account read, token revoke.

Errors name the failing step only. Codes, verifiers and tokens never reach a log.
"""

import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Annotated

import httpx
from fastapi import Depends

from premove.settings import Settings, get_settings

logger = logging.getLogger(__name__)

TIMEOUT_S = 10.0
# Lichess answers 404 to some default user agents.
USER_AGENT = "Premove (chess trainer; sign-in)"


class LichessError(Exception):
    """A Lichess call failed: an error status, a network error or an odd body."""


@dataclass(frozen=True)
class LichessAccount:
    """The account fields that sign-in uses."""

    id: str
    username: str
    disabled: bool


async def get_lichess_client(
    settings: Annotated[Settings, Depends(get_settings)],
) -> AsyncIterator[httpx.AsyncClient]:
    """Yield an HTTP client for Lichess. Tests replace it with a mocked transport."""
    async with httpx.AsyncClient(
        base_url=settings.lichess_url, timeout=TIMEOUT_S, headers={"User-Agent": USER_AGENT}
    ) as client:
        yield client


async def exchange_code(
    client: httpx.AsyncClient, *, code: str, verifier: str, redirect_uri: str, client_id: str
) -> str:
    """Trade an authorization code for an access token. PKCE, so no client secret.

    Raises:
        LichessError: The call failed or the body has no token.
    """
    form = {
        "grant_type": "authorization_code",
        "code": code,
        "code_verifier": verifier,
        "redirect_uri": redirect_uri,
        "client_id": client_id,
    }
    body = await _call(client, "POST", "/api/token", data=form)
    token = body.get("access_token")
    if not isinstance(token, str) or not token:
        raise LichessError("token body has no access_token")
    return token


async def read_account(client: httpx.AsyncClient, token: str) -> LichessAccount:
    """Read the signed-in account. Needs no scope.

    Raises:
        LichessError: The call failed or the body lacks `id` or `username`.
    """
    body = await _call(client, "GET", "/api/account", headers=_bearer(token))
    account_id, username = body.get("id"), body.get("username")
    if not isinstance(account_id, str) or not isinstance(username, str):
        raise LichessError("account body lacks id or username")
    return LichessAccount(id=account_id, username=username, disabled=body.get("disabled") is True)


async def revoke_token(client: httpx.AsyncClient, token: str) -> None:
    """Revoke the access token. Best effort: a failure is logged, not raised.

    A token left alive expires on its own after about a year.
    """
    try:
        response = await client.delete("/api/token", headers=_bearer(token))
        response.raise_for_status()
    except httpx.HTTPError as exc:
        logger.warning("Lichess token revoke failed: %s", type(exc).__name__)


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _call(
    client: httpx.AsyncClient,
    method: str,
    path: str,
    data: dict[str, str] | None = None,
    headers: dict[str, str] | None = None,
) -> dict[str, object]:
    try:
        response = await client.request(method, path, data=data, headers=headers)
        response.raise_for_status()
        body = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        # The message can hold the URL. Raise with the class name only.
        raise LichessError(f"{method} {path}: {type(exc).__name__}") from None
    if not isinstance(body, dict):
        raise LichessError(f"{method} {path}: body is not an object")
    return body
