"""The Google calls that sign-in needs: token exchange and the userinfo read.

We read identity from the userinfo endpoint with the token we just received, over TLS.
So no ID token decoding and no JWT library. Errors name the failing step only.
Codes, verifiers, tokens and emails never reach a log.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass

import httpx

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
# The account id and the email. No name or photo.
SCOPE = "openid email"
TIMEOUT_S = 10.0


class GoogleError(Exception):
    """A Google call failed: an error status, a network error or an odd body."""


@dataclass(frozen=True)
class GoogleAccount:
    """The userinfo fields that sign-in uses. `sub` is Google's stable account id."""

    sub: str
    email: str
    email_verified: bool


async def get_google_client() -> AsyncIterator[httpx.AsyncClient]:
    """Yield an HTTP client for Google. Tests replace it with a mocked transport."""
    async with httpx.AsyncClient(timeout=TIMEOUT_S) as client:
        yield client


async def exchange_code(
    client: httpx.AsyncClient,
    *,
    code: str,
    verifier: str,
    redirect_uri: str,
    client_id: str,
    client_secret: str,
) -> str:
    """Trade an authorization code for an access token. Google wants the secret and PKCE.

    Raises:
        GoogleError: The call failed or the body has no token.
    """
    form = {
        "grant_type": "authorization_code",
        "code": code,
        "code_verifier": verifier,
        "redirect_uri": redirect_uri,
        "client_id": client_id,
        "client_secret": client_secret,
    }
    body = await _call(client, "POST", TOKEN_URL, data=form)
    token = body.get("access_token")
    if not isinstance(token, str) or not token:
        raise GoogleError("token body has no access_token")
    return token


async def read_account(client: httpx.AsyncClient, token: str) -> GoogleAccount:
    """Read the signed-in account from the userinfo endpoint.

    Raises:
        GoogleError: The call failed or the body lacks `sub` or `email`.
    """
    body = await _call(client, "GET", USERINFO_URL, headers={"Authorization": f"Bearer {token}"})
    sub, email = body.get("sub"), body.get("email")
    if not isinstance(sub, str) or not sub or not isinstance(email, str) or not email:
        raise GoogleError("userinfo body lacks sub or email")
    return GoogleAccount(sub=sub, email=email, email_verified=body.get("email_verified") is True)


async def _call(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    data: dict[str, str] | None = None,
    headers: dict[str, str] | None = None,
) -> dict[str, object]:
    try:
        response = await client.request(method, url, data=data, headers=headers)
        response.raise_for_status()
        body = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        # The message can hold the URL. Raise with the class name only.
        raise GoogleError(f"{method} {url}: {type(exc).__name__}") from None
    if not isinstance(body, dict):
        raise GoogleError(f"{method} {url}: body is not an object")
    return body
