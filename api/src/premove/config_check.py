"""Check the settings against the production rules, whatever `APP_ENV` says.

Run from the repo root: `uv run python -m premove.config_check`. It reads `.env`
like the API. It prints "Production config OK" and exits 0, or prints one failed
field name per line and exits 1. Run it before setting `APP_ENV=production`.
"""

import sys

from pydantic import ValidationError

from premove.settings import Settings, production_problems


def main() -> int:
    """Print the check result.

    Returns:
        The exit code: 0 when every rule passes, else 1.
    """
    try:
        settings = Settings()
    except ValidationError as exc:
        # Field names only. Pydantic's own message prints the input values.
        for error in exc.errors():
            print(".".join(str(part) for part in error["loc"]))
        return 1
    problems = production_problems(settings)
    for field in problems:
        print(field)
    if problems:
        return 1
    print("Production config OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
