"""Write the API's OpenAPI schema to a file for the TypeScript client.

Run from the repo root:
    uv run python -m premove.openapi_export packages/api-client/openapi.json
"""

import json
import sys
from pathlib import Path

from premove.main import create_app


def main(argv: list[str] | None = None) -> None:
    """Write the schema to the one path in `argv`.

    Args:
        argv: Command arguments. If None, read `sys.argv`.
    """
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        raise SystemExit("usage: python -m premove.openapi_export <output.json>")
    # app.openapi() needs no lifespan, so no Postgres or Valkey.
    schema = create_app().openapi()
    text = json.dumps(schema, indent=2, sort_keys=True) + "\n"
    # LF on every OS, so the CI drift check matches files written on Windows.
    with Path(args[0]).open("w", encoding="utf-8", newline="\n") as f:
        f.write(text)


if __name__ == "__main__":
    main()
