"""Centralized JeepOS application logging configuration."""

import logging
import os

from logging.handlers import RotatingFileHandler
from pathlib import Path


DEFAULT_LOG_FILE = "jeepos.log"
LOG_FILE_ENV = "JEEPOS_LOG_FILE"

MAX_LOG_BYTES = 5 * 1024 * 1024
LOG_BACKUP_COUNT = 4

LOG_FORMAT = (
    "%(asctime)s %(levelname)s %(name)s: %(message)s"
)


class JeepOSFileHandler(RotatingFileHandler):
    """Rotating file handler with restricted file permissions."""

    def _open(self):
        def opener(path, flags):
            return os.open(path, flags, 0o600)

        return open(
            self.baseFilename,
            self.mode,
            encoding=self.encoding,
            errors=self.errors,
            opener=opener,
        )


def resolve_log_file():
    """Resolve the configured application log location."""

    configured = os.environ.get(LOG_FILE_ENV)

    if configured is None:
        return Path(DEFAULT_LOG_FILE)

    if not configured.strip():
        raise ValueError(
            f"{LOG_FILE_ENV} cannot be empty"
        )

    return Path(configured).expanduser()


def configure_logging(debug=False):
    """Configure rotating application logs."""

    log_file = resolve_log_file()

    handler = JeepOSFileHandler(
        filename=log_file,
        maxBytes=MAX_LOG_BYTES,
        backupCount=LOG_BACKUP_COUNT,
        encoding="utf-8",
    )

    try:
        logging.basicConfig(
            level=logging.DEBUG if debug else logging.INFO,
            format=LOG_FORMAT,
            handlers=[handler],
            force=True,
        )
    except Exception:
        handler.close()
        raise

    # Route python-obd messages through JeepOS logging.
    obd_logger = logging.getLogger("obd")

    for existing_handler in list(obd_logger.handlers):
        obd_logger.removeHandler(existing_handler)

    obd_logger.setLevel(logging.NOTSET)
    obd_logger.propagate = True

    return log_file
