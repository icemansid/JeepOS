"""Historical telemetry clock quality and boot identification."""

import logging
import math
import subprocess
import time

from pathlib import Path
from threading import Event, Lock, Thread
from uuid import UUID


logger = logging.getLogger(__name__)


def read_boot_id(
    path="/proc/sys/kernel/random/boot_id",
):
    """Return the operating system boot session identifier."""

    value = Path(path).read_text(
        encoding="ascii"
    ).strip()

    return str(UUID(value))


def probe_ntp():
    """Determine whether systemd reports synchronized time."""

    try:

        result = subprocess.run(
            [
                "timedatectl",
                "show",
                "-p",
                "NTPSynchronized",
                "--value",
            ],
            capture_output=True,
            text=True,
            timeout=2,
            check=True,
        )

        return (
            result.stdout.strip().lower() == "yes"
        )

    except (
        OSError,
        subprocess.SubprocessError,
    ):

        return False


class ClockQualityMonitor:
    """Maintain clock quality without blocking snapshot capture."""

    def __init__(
        self,
        *,
        interval=30.0,
        probe=probe_ntp,
        monotonic=time.monotonic,
    ):

        if not math.isfinite(interval) or interval <= 0:
            raise ValueError("Invalid clock check interval")

        self.interval = interval
        self.probe = probe
        self.monotonic = monotonic

        self._quality = "unverified"
        self._checked_at = None

        self._lock = Lock()
        self._stop = Event()
        self._thread = None

    def refresh(self):
        """Refresh cached clock quality."""

        try:

            synchronized = self.probe()

        except Exception:

            logger.exception(
                "Clock synchronization check failed"
            )

            synchronized = False

        quality = (
            "ntp"
            if synchronized is True
            else "unverified"
        )

        with self._lock:

            self._quality = quality
            self._checked_at = self.monotonic()

        return quality

    def quality(self):
        """Return cached quality without executing system commands."""

        with self._lock:

            if self._checked_at is None:
                return "unverified"

            age = (
                self.monotonic() - self._checked_at
            )

            if age < 0 or age > self.interval * 2:
                return "unverified"

            return self._quality

    def start(self):

        with self._lock:

            if (
                self._thread is not None
                or self._stop.is_set()
            ):
                return False

            self._thread = Thread(
                target=self._run,
                name="jeepos-clock",
                daemon=True,
            )

            self._thread.start()

            return True

    def _run(self):

        while not self._stop.is_set():

            self.refresh()

            if self._stop.wait(self.interval):
                break

    def stop(self, timeout=3.0):

        with self._lock:

            self._stop.set()
            thread = self._thread

        if thread is None:
            return True

        thread.join(timeout)

        return not thread.is_alive()
