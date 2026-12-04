import logging
import time

from threading import Event, Lock, Thread
from typing import Callable, Optional

from src.obd.cache import TelemetryCache
from src.obd.sensors import SENSORS


logger = logging.getLogger(__name__)


class SensorPoller:
    """Background scheduler for sequential sensor requests."""

    def __init__(
        self,
        cache: TelemetryCache,
        reader: Callable[[str], Optional[float]],
    ):
        self.cache = cache
        self.reader = reader

        self._stop_event = Event()
        self._lifecycle_lock = Lock()
        self._thread: Optional[Thread] = None

    def start(self) -> None:
        """Start the background polling thread."""

        with self._lifecycle_lock:
            if self.is_running():
                return

            self._stop_event.clear()

            self._thread = Thread(
                target=self._run,
                name="JeepOS-SensorPoller",
                daemon=True,
            )

            self._thread.start()

    def stop(self, timeout: float = 5.0) -> bool:
        """Request shutdown and wait for the worker."""

        with self._lifecycle_lock:
            self._stop_event.set()

            if self._thread is not None:
                self._thread.join(timeout=timeout)

            return not self.is_running()

    def is_running(self) -> bool:
        """Return whether the polling thread is active."""

        return (
            self._thread is not None
            and self._thread.is_alive()
        )

    def _poll_sensor(self, name: str) -> None:
        """Perform a single sensor request."""

        try:
            value = self.reader(name)

            if value is None:
                self.cache.record_failure(name)
            else:
                self.cache.update(name, value)

        except Exception:
            self.cache.record_failure(name)

            logger.debug(
                "Sensor request failed: %s",
                name,
                exc_info=True,
            )

    def _run(self) -> None:
        """Execute the polling scheduler."""

        now = time.monotonic()

        next_due = {
            name: now
            for name in SENSORS
        }

        while not self._stop_event.is_set():

            active = [
                name
                for name in SENSORS
                if self.cache.get_sensor(name).supported
            ]

            if not active:
                self._stop_event.wait(0.25)
                continue

            name = min(
                active,
                key=lambda sensor: (
                    next_due[sensor],
                    SENSORS[sensor].poll_interval,
                ),
            )

            now = time.monotonic()
            delay = next_due[name] - now

            if delay > 0:
                self._stop_event.wait(
                    min(delay, 0.25)
                )
                continue

            if self._stop_event.is_set():
                break

            self._poll_sensor(name)

            interval = SENSORS[name].poll_interval
            finished = time.monotonic()

            next_due[name] += interval

            if next_due[name] <= finished:
                next_due[name] = finished + interval
