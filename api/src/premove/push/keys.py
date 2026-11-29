"""Print a new VAPID key pair as `.env` lines.

Run it once before production: `uv run python -m premove.push.keys`. The output holds the
private key. Copy both lines into `.env` and keep them out of chat and out of git.
"""

from cryptography.hazmat.primitives import serialization
from py_vapid import Vapid
from py_vapid.utils import b64urlencode


def new_key_lines() -> list[str]:
    """Return `VAPID_PUBLIC_KEY=` and `VAPID_PRIVATE_KEY=` lines for a new P-256 pair.

    Both values are base64url with no padding. The public key is the 65-byte uncompressed
    point the browser takes as `applicationServerKey`. The private key is the 32-byte raw
    scalar that pywebpush reads.
    """
    vapid = Vapid()
    vapid.generate_keys()
    public = vapid.public_key.public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    private = vapid.private_key.private_numbers().private_value.to_bytes(32)
    return [
        f"VAPID_PUBLIC_KEY={b64urlencode(public)}",
        f"VAPID_PRIVATE_KEY={b64urlencode(private)}",
    ]


if __name__ == "__main__":
    print("\n".join(new_key_lines()))
