from dataclasses import dataclass
from enum import StrEnum
from threading import RLock
import time


class ConnectionState(StrEnum):
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    ADAPTER_ONLY = "adapter_only"
    DEGRADED = "degraded"
    RECONNECTING = "reconnecting"


@dataclass(frozen=True)
class HealthConfig:
    degraded_after: float = 2.0
    disconnected_after: float = 5.0
    degraded_failures: int = 3
    disconnected_failures: int = 10
    reconnect_interval: float = 5.0


class ConnectionHealth:
    """Track actual ECU communication health."""

    def __init__(
        self,
        config: HealthConfig | None = None,
    ):
        self.config = config or HealthConfig()
        self._lock = RLock()
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self._started_at = time.monotonic()
            self._last_success = None
            self._consecutive_failures = 0
            self._successful_requests = 0
            self._failed_requests = 0

    def reset_for_recovery(self) -> None:
        """Restart ECU health monitoring without clearing totals."""

        with self._lock:
            self._started_at = time.monotonic()
            self._last_success = None
            self._consecutive_failures = 0

    def record_success(self) -> None:
        with self._lock:
            self._last_success = time.monotonic()
            self._consecutive_failures = 0
            self._successful_requests += 1

    def record_failure(self) -> None:
        with self._lock:
            self._consecutive_failures += 1
            self._failed_requests += 1

    def age_seconds(self) -> float:
        with self._lock:
            reference = (
                self._last_success
                if self._last_success is not None
                else self._started_at
            )

            return time.monotonic() - reference

    def state(self) -> ConnectionState:
        with self._lock:
            age = self.age_seconds()

            if (
                age >= self.config.disconnected_after
                or self._consecutive_failures
                >= self.config.disconnected_failures
            ):
                return ConnectionState.DISCONNECTED

            if (
                age >= self.config.degraded_after
                or self._consecutive_failures
                >= self.config.degraded_failures
            ):
                return ConnectionState.DEGRADED

            if self._last_success is None:
                return ConnectionState.CONNECTING

            return ConnectionState.CONNECTED

    def needs_reconnect(self) -> bool:
        return (
            self.state()
            == ConnectionState.DISCONNECTED
        )

    def statistics(self) -> dict:
        with self._lock:
            total = (
                self._successful_requests
                + self._failed_requests
            )

            return {
                "state": self.state().value,
                "successful_requests":
                    self._successful_requests,
                "failed_requests":
                    self._failed_requests,
                "consecutive_failures":
                    self._consecutive_failures,
                "last_success_age":
                    self.age_seconds()
                    if self._last_success is not None
                    else None,
                "success_rate": (
                    self._successful_requests / total * 100
                    if total
                    else None
                ),
            }
