"""Centralized JeepOS application logging configuration."""

import logging
import os
import time
from datetime import datetime
from threading import Lock
from zoneinfo import ZoneInfo

from logging.handlers import RotatingFileHandler
from pathlib import Path


DEFAULT_LOG_FILE = "jeepos.log"
LOG_FILE_ENV = "JEEPOS_LOG_FILE"

MAX_LOG_BYTES = 5 * 1024 * 1024
LOG_BACKUP_COUNT = 4

LOG_FORMAT = (
    "%(asctime)s %(levelname)s %(name)s: %(message)s"
)


class CentralFormatter(logging.Formatter):
    zone = ZoneInfo("America/Chicago")

    def formatTime(self, record, datefmt=None):
        dt = datetime.fromtimestamp(record.created, self.zone)
        return f"{dt:%Y-%m-%d %H:%M:%S}.{dt.microsecond // 1000:03d} {dt:%Z}"


class RepeatFilter:
    sources = {
        "obd.obd", "obd.elm327", "obd.OBDCommand",
        "src.obd.vehicle", "src.obd.supervisor",
    }
    prefixes = (
        "Sending command: b'0100'", "Sending command: b'0900'",
        "Sending command: b'ATRV'", "b'0100': Supported PIDs",
        "No valid data for PID listing command: b'0100'",
        "finished querying with ", "==========", "Connected Successfully: PORT=",
        "Initializing ELM327: PORT=", "Using OBD-II adapter:",
        "No recognized OBD-II adapter found.",
    )
    exact = {
        "Adapter connected, but ECU communication could not be verified",
        "Adapter-only polling started", "Attempting ECU communication recovery",
        "querying for supported commands", "Closing connection", "closing port",
        "Explicit port defined", "Connection state: reconnecting -> adapter_only",
        "Connection state: adapter_only -> reconnecting",
        "Connection state: connecting -> reconnecting",
        "Connection state: reconnecting -> connecting",
    }

    def __init__(self):
        self.seen = {}
        self.lock = Lock()

    def filter(self, record):
        if (record.name not in self.sources or record.exc_info
                or record.levelno not in (logging.INFO, logging.WARNING)):
            return True
        msg = record.getMessage()
        with self.lock:
            if msg == "ECU communication recovered" or msg.endswith(" -> connected"):
                self.seen.clear()
                return True
            if msg not in self.exact and not msg.startswith(self.prefixes):
                return True
            key = (record.name, record.levelno, msg)
            now = time.monotonic()
            if key not in self.seen and len(self.seen) >= 128:
                self.seen.pop(next(iter(self.seen)))
            first, count = self.seen.get(key, (now - 301, 0))
            if now - first < 300:
                self.seen[key] = (first, count + 1)
                return False
            self.seen[key] = (now, 0)
            if count:
                record.msg = f"{msg} [{count} repeats suppressed]"
                record.args = ()
            return True


def quarantine(path):
    if path.is_symlink() or not path.is_file():
        return None
    with path.open("rb") as f:
        if not any(b"\x00" in block for block in iter(lambda: f.read(65536), b"")):
            return None
    path.chmod(0o600)
    for number in (1, 2):
        dest = path.with_name(f"{path.name}.nul.{number}")
        try:
            os.link(path, dest)
        except FileExistsError:
            continue
        path.unlink()
        return f"Preserved log containing NUL bytes at {dest}"
    return "NUL archive slots full; existing log retained"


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

    try:
        notice = quarantine(log_file)
    except OSError as exc:
        notice = f"Log integrity check failed: {exc}"

    handler = JeepOSFileHandler(
        filename=log_file,
        maxBytes=MAX_LOG_BYTES,
        backupCount=LOG_BACKUP_COUNT,
        encoding="utf-8",
    )

    try:
        handler.setFormatter(CentralFormatter(LOG_FORMAT))
        if not debug:
            handler.addFilter(RepeatFilter())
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

    if notice:
        logging.warning("%s", notice)
    return log_file
