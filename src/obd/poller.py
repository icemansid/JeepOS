import logging
import time

from threading import Event, Lock, Thread
from typing import Callable, Optional

from src.obd.cache import TelemetryCache
from src.obd.diagnostics import SensorValue


logger = logging.getLogger(__name__)


class SensorPoller:
    """Background scheduler for sequential sensor requests."""

    def __init__(
        self,
        cache: TelemetryCache,
        reader: Callable[[str], Optional[SensorValue]],
    ):
        self.cache = cache
        self.configs = cache.configs
        self.reader = reader

        self._stop_event = Event()
        self._lifecycle_lock = Lock()
        self._selection_lock = Lock()
        self._enabled_sensors = frozenset(self.configs)
        self._thread: Optional[Thread] = None

    def set_enabled_sensors(self, names) -> None:
        """Select sensors eligible for polling."""

        selected = frozenset(names)
        unknown = selected.difference(self.configs)

        if unknown:
            raise ValueError(
                f"Unknown sensors: {sorted(unknown)}"
            )

        with self._selection_lock:
            self._enabled_sensors = selected

    def enabled_sensors(self) -> frozenset[str]:
        """Return an immutable polling selection."""

        with self._selection_lock:
            return self._enabled_sensors

    def enable_all_sensors(self) -> None:
        """Restore polling eligibility for all sensors."""

        self.set_enabled_sensors(self.configs)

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
            for name in self.configs
        }

        while not self._stop_event.is_set():

            enabled = self.enabled_sensors()

            active = [
                name
                for name in self.configs
                if name in enabled
                and self.cache.get_sensor(name).supported
            ]

            if not active:
                self._stop_event.wait(0.25)
                continue

            name = min(
                active,
                key=lambda sensor: (
                    next_due[sensor],
                    self.configs[sensor].poll_interval,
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

            if name not in self.enabled_sensors():
                continue

            self._poll_sensor(name)

            interval = self.configs[name].poll_interval
            finished = time.monotonic()

            next_due[name] += interval

            if next_due[name] <= finished:
                next_due[name] = finished + interval
