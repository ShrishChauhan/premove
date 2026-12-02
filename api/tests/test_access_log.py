import logging
from collections.abc import Iterator

import pytest

from premove import access_log

ACCESS_FORMAT = '%s - "%s %s HTTP/%s" %d'


def uvicorn_record(path: str) -> logging.LogRecord:
    # The shape of uvicorn's access log call (h11_impl.py and httptools_impl.py).
    return logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        1,
        ACCESS_FORMAT,
        ("203.0.113.1:5000", "GET", path, "1.1", 302),
        None,
    )


@pytest.fixture
def access_logger() -> Iterator[logging.Logger]:
    logger = logging.getLogger("uvicorn.access")
    before = list(logger.filters)
    yield logger
    logger.filters = before


def test_query_string_is_dropped() -> None:
    record = uvicorn_record("/auth/lichess/callback?code=secret-code&state=s")

    assert access_log.StripQueryFilter().filter(record) is True
    assert record.getMessage() == '203.0.113.1:5000 - "GET /auth/lichess/callback HTTP/1.1" 302'


def test_path_without_query_is_unchanged() -> None:
    record = uvicorn_record("/me")

    access_log.StripQueryFilter().filter(record)

    assert record.getMessage() == '203.0.113.1:5000 - "GET /me HTTP/1.1" 302'


def test_other_record_shapes_pass_unchanged() -> None:
    record = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, "%s", ("a?b",), None)

    assert access_log.StripQueryFilter().filter(record) is True
    assert record.args == ("a?b",)


def test_install_adds_one_filter(access_logger: logging.Logger) -> None:
    access_log.install()
    access_log.install()

    filters = [f for f in access_logger.filters if isinstance(f, access_log.StripQueryFilter)]
    assert len(filters) == 1
