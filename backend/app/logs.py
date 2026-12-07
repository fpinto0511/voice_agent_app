import logging
import sys
from collections.abc import Iterator
from contextlib import contextmanager


@contextmanager
def stdout_logging() -> Iterator[None]:
    """Send our own log records (`app.*`) to stdout, where Cloud Run collects them, while the app runs.

    uvicorn configures only its own loggers, so without this the INFO line of each ask would be dropped.
    The handler is removed again on shutdown so it never outlives the stream it writes to.
    """
    app_logger = logging.getLogger("app")
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(message)s"))  # the message is already one JSON line
    previous_level = app_logger.level
    app_logger.addHandler(handler)
    app_logger.setLevel(logging.INFO)
    try:
        yield
    finally:
        app_logger.removeHandler(handler)
        app_logger.setLevel(previous_level)
