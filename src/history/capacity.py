"""Conservative storage limits for historical telemetry."""

import shutil

from pathlib import Path

from src.history.store import HistoryStore


MIB = 1024 * 1024

DEFAULT_MAX_BYTES = 512 * MIB
DEFAULT_MIN_FREE_BYTES = 512 * MIB


class HistoryCapacityError(RuntimeError):
    """Historical storage capacity has been exhausted."""


def database_size(path):
    """Include database and SQLite auxiliary files."""

    path = Path(path)

    total = 0

    for suffix in ("", "-wal", "-shm", "-journal"):

        candidate = Path(str(path) + suffix)

        try:
            total += candidate.stat().st_size
        except FileNotFoundError:
            pass

    return total


def available_space(path):
    """Measure free space on the destination filesystem."""

    directory = Path(path).parent

    while not directory.exists():
        directory = directory.parent

    return shutil.disk_usage(directory).free


def check_capacity(
    path,
    *,
    max_bytes=DEFAULT_MAX_BYTES,
    min_free_bytes=DEFAULT_MIN_FREE_BYTES,
):
    """Reject additional writes when storage is constrained."""

    if database_size(path) >= max_bytes:
        raise HistoryCapacityError(
            "Historical database storage threshold reached"
        )

    if available_space(path) < min_free_bytes:
        raise HistoryCapacityError(
            "Insufficient free space for historical recording"
        )


class CapacityLimitedStore(HistoryStore):
    """Apply capacity checks before historical database writes."""

    def __init__(
        self,
        path,
        *,
        max_bytes=DEFAULT_MAX_BYTES,
        min_free_bytes=DEFAULT_MIN_FREE_BYTES,
    ):

        if type(max_bytes) is not int or max_bytes <= 0:
            raise ValueError("Invalid database size threshold")

        if (
            type(min_free_bytes) is not int
            or min_free_bytes < 0
        ):
            raise ValueError("Invalid free space threshold")

        self._capacity_path = Path(path).absolute()
        self._capacity_max_bytes = max_bytes
        self._capacity_min_free_bytes = min_free_bytes

        self._check_capacity()

        super().__init__(path)

    def _check_capacity(self):

        check_capacity(
            self._capacity_path,
            max_bytes=self._capacity_max_bytes,
            min_free_bytes=self._capacity_min_free_bytes,
        )

    def append_many(self, records):

        self._check_capacity()

        return super().append_many(records)
