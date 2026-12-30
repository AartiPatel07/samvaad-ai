"""Logging setup shared by the whole application."""

import logging
from contextvars import ContextVar

LOG_FORMAT = "%(asctime)s | %(levelname)s | %(request_id)s | %(name)s | %(message)s"
# These log full request URLs or chatter at INFO level.
NOISY_LOGGERS = ("httpx", "httpx2", "google_genai")

request_id_variable: ContextVar[str] = ContextVar("request_id", default="-")


class RequestIdFilter(logging.Filter):
    """Add the id of the current request to every log line."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_variable.get()
        return True


def configure_logging(level: str = "INFO") -> None:
    """Configure the root logger.

    Args:
        level: Minimum severity to print, for example "INFO" or "DEBUG".
    """
    handler = logging.StreamHandler()
    handler.addFilter(RequestIdFilter())
    logging.basicConfig(level=level, format=LOG_FORMAT, handlers=[handler], force=True)
    for name in NOISY_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
