"""JSON logs that carry the current request and workflow ids."""

import json
import logging
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import TextIO

_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)
_workflow_id: ContextVar[str | None] = ContextVar("workflow_id", default=None)

# Attributes every LogRecord has. Anything else came from `extra=`.
# uvicorn's `color_message` only repeats the message with terminal colour codes.
_IGNORED_ATTRS = frozenset(vars(logging.makeLogRecord({}))) | {
    "message",
    "asctime",
    "taskName",
    "color_message",
}
_UVICORN_LOGGERS = ("uvicorn", "uvicorn.error", "uvicorn.access")


@contextmanager
def log_context(*, request_id: str | None = None, workflow_id: str | None = None) -> Iterator[None]:
    """Attach ids to every log line in this block. Omitted ids keep their outer value."""
    tokens = [
        (var, var.set(value))
        for var, value in ((_request_id, request_id), (_workflow_id, workflow_id))
        if value is not None
    ]
    try:
        yield
    finally:
        for var, token in tokens:
            var.reset(token)


class JsonFormatter(logging.Formatter):
    """Format each record as one line of JSON."""

    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": _request_id.get(),
            "workflow_id": _workflow_id.get(),
        }
        for key, value in vars(record).items():
            if key not in _IGNORED_ATTRS and key not in entry:
                entry[key] = value
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        if record.stack_info:
            entry["stack"] = self.formatStack(record.stack_info)
        return json.dumps(entry, default=str)


class StdoutHandler(logging.StreamHandler):
    """Write to whatever `sys.stdout` is now, so a replaced stream is never used after closing."""

    def __init__(self) -> None:
        logging.Handler.__init__(self)

    @property
    def stream(self) -> TextIO:
        return sys.stdout


def setup_logging(level: int | str = logging.INFO) -> None:
    """Send all logs, including uvicorn's, to stdout as JSON. Safe to call more than once."""
    handler = StdoutHandler()
    handler.setFormatter(JsonFormatter())

    root = logging.getLogger()
    for existing in root.handlers[:]:
        if isinstance(existing, StdoutHandler):
            root.removeHandler(existing)
    root.addHandler(handler)
    root.setLevel(level)

    # uvicorn installs its own plain-text handlers; route its records through ours instead.
    for name in _UVICORN_LOGGERS:
        logger = logging.getLogger(name)
        logger.handlers.clear()
        logger.propagate = True
