"""N3 and F13: every log line is JSON and carries the request and workflow ids."""

import asyncio
import json
import logging

import pytest

from app.core.logging import log_context, setup_logging

UVICORN = ("uvicorn", "uvicorn.error", "uvicorn.access")


@pytest.fixture(autouse=True)
def restore_logging():
    loggers = [logging.getLogger(name) for name in (None, *UVICORN)]
    saved = [(log, log.handlers[:], log.level, log.propagate) for log in loggers]
    yield
    for log, handlers, level, propagate in saved:
        log.handlers[:] = handlers
        log.setLevel(level)
        log.propagate = propagate


@pytest.fixture
def read_logs(capsys):
    setup_logging()
    return lambda: [json.loads(line) for line in capsys.readouterr().out.splitlines()]


def test_n3_ids_are_null_when_unset(read_logs):
    logging.getLogger("demo").info("hello %s", "world")
    [entry] = read_logs()
    assert entry["message"] == "hello world"
    assert (entry["level"], entry["logger"]) == ("INFO", "demo")
    assert entry["timestamp"].endswith("+00:00")
    assert entry["request_id"] is None
    assert entry["workflow_id"] is None


def test_n3_context_nests_and_resets(read_logs):
    log = logging.getLogger("demo")
    with log_context(request_id="r1"):
        with log_context(workflow_id="w1"):
            log.info("inner")
        log.info("outer")
    with pytest.raises(RuntimeError), log_context(request_id="r2"):
        raise RuntimeError
    log.info("after")
    ids = [(entry["request_id"], entry["workflow_id"]) for entry in read_logs()]
    assert ids == [("r1", "w1"), ("r1", None), (None, None)]


async def _log_twice(name: str) -> None:
    with log_context(request_id=name):
        logging.getLogger("demo").info(name)
        await asyncio.sleep(0)
        logging.getLogger("demo").info(name)


def test_n3_concurrent_requests_do_not_share_ids(read_logs):
    async def run() -> None:
        await asyncio.gather(_log_twice("a"), _log_twice("b"))

    asyncio.run(run())
    entries = read_logs()
    assert len(entries) == 4
    assert all(entry["request_id"] == entry["message"] for entry in entries)


def test_extra_fields_are_kept_but_cannot_replace_ids(read_logs):
    with log_context(request_id="real"):
        logging.getLogger("demo").info(
            "x", extra={"duration_ms": 5, "value": object(), "request_id": "forged"}
        )
    [entry] = read_logs()
    assert entry["duration_ms"] == 5
    assert entry["request_id"] == "real"


def test_exception_stays_on_one_line(read_logs):
    try:
        raise ValueError("line one\nline two")
    except ValueError:
        logging.getLogger("demo").exception("failed")
    [entry] = read_logs()
    assert "ValueError: line one\nline two" in entry["exception"]


def test_setup_twice_does_not_duplicate_lines(read_logs):
    setup_logging()
    logging.getLogger("demo").info("once")
    assert len(read_logs()) == 1


def test_uvicorn_logs_are_json(read_logs):
    access = logging.getLogger("uvicorn.access")
    access.addHandler(logging.StreamHandler())
    access.propagate = False
    setup_logging()
    access.info("GET /health", extra={"color_message": "\x1b[1mGET /health"})
    [entry] = read_logs()
    assert entry["logger"] == "uvicorn.access"
    assert "color_message" not in entry
