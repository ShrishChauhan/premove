"""PKCE values for the OAuth authorization code flow (RFC 7636)."""

import base64
import hashlib
import secrets


def make_verifier() -> str:
    """Return a random code verifier of 64 URL-safe characters."""
    return secrets.token_urlsafe(48)


def challenge_s256(verifier: str) -> str:
    """Return the S256 challenge: base64url of the verifier's SHA-256, without padding."""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def make_state() -> str:
    """Return a random state that ties the callback to this browser's start."""
    return secrets.token_urlsafe(24)
