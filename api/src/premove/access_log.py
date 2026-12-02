"""Keep query strings out of uvicorn's access log.

The OAuth callback URL carries the Lichess code in its query. Paths alone are
enough to read traffic.
"""

import logging

ACCESS_LOGGER = "uvicorn.access"
# uvicorn's access args: (client_addr, method, full_path, http_version, status_code).
ACCESS_ARGS = 5
PATH_ARG = 2


class StripQueryFilter(logging.Filter):
    """Drop the query string from the path in uvicorn access records.

    A record of any other shape passes unchanged.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        """Rewrite the path argument in place. Never drops a record."""
        args = record.args
        if isinstance(args, tuple) and len(args) == ACCESS_ARGS:
            path = args[PATH_ARG]
            if isinstance(path, str) and "?" in path:
                record.args = (*args[:PATH_ARG], path.partition("?")[0], *args[PATH_ARG + 1 :])
        return True


def install() -> None:
    """Add the filter to uvicorn's access logger once.

    Uvicorn configures logging before it imports the app, in every worker process,
    so a filter added at app creation stays in place.
    """
    logger = logging.getLogger(ACCESS_LOGGER)
    if not any(isinstance(f, StripQueryFilter) for f in logger.filters):
        logger.addFilter(StripQueryFilter())
