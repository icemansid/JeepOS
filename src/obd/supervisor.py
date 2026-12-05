import logging
from math import isfinite

from threading import Event, Lock, Thread

from src.obd.health import ConnectionState
from src.obd.source import VehicleDataSource
from src.obd.telemetry import VehicleTelemetry
from src.obd.vehicle import OBDVehicle


logger = logging.getLogger(__name__)


class ConnectionSupervisor(VehicleDataSource):
    """Manage physical vehicle connection and recovery."""

    def __init__(
        self,
        vehicle: OBDVehicle,
        reconnect_interval: float = 5.0,
        monitor_interval: float = 0.25,
        shutdown_timeout: float = 30.0,
    ):
        if reconnect_interval <= 0 or monitor_interval <= 0:
            raise ValueError("Intervals must be positive")

        if (
            not isfinite(shutdown_timeout)
            or shutdown_timeout <= 0
        ):
            raise ValueError("Shutdown timeout must be positive")

        self.vehicle = vehicle
        self.reconnect_interval = reconnect_interval
        self.monitor_interval = monitor_interval
        self.shutdown_timeout = shutdown_timeout

        self._stop_event = Event()
        self._state_lock = Lock()
        self._lifecycle_lock = Lock()
        self._thread = None
        self._cleanup_error = None

        self._state = ConnectionState.DISCONNECTED
        self._connection_attempts = 0
        self._successful_connections = 0
        self._connection_losses = 0

    def _set_state(self, state: ConnectionState) -> None:
        with self._state_lock:
            previous = self._state
            self._state = state

        if previous != state:
            logger.info(
                "Connection state: %s -> %s",
                previous.value,
                state.value,
            )

    def state(self) -> ConnectionState:
        with self._state_lock:
            return self._state

    def is_running(self) -> bool:
        return (
            self._thread is not None
            and self._thread.is_alive()
        )

    def connect(self) -> bool:
        """Start supervising the vehicle connection."""

        with self._lifecycle_lock:
            if self.is_running():
                return not self._stop_event.is_set()

            if self._cleanup_error is not None:
                raise RuntimeError(
                    "Previous vehicle cleanup failed"
                ) from self._cleanup_error

            self._stop_event.clear()
            self._set_state(ConnectionState.CONNECTING)

            self._thread = Thread(
                target=self._run,
                name="JeepOS-ConnectionSupervisor",
                daemon=True,
            )

            self._thread.start()

        return True

    def disconnect(self) -> None:
        """Stop the supervisor and release the vehicle."""

        with self._lifecycle_lock:
            self._stop_event.set()

            if self._thread is not None:
                self._thread.join(
                    timeout=self.shutdown_timeout
                )

                if self._thread.is_alive():
                    raise RuntimeError(
                        "Connection supervisor shutdown timed out"
                    )

            if self._cleanup_error is not None:
                raise RuntimeError(
                    "Vehicle cleanup failed"
                ) from self._cleanup_error

    def is_connected(self) -> bool:
        return self.state() in (
            ConnectionState.CONNECTED,
            ConnectionState.DEGRADED,
        )

    def read(self) -> VehicleTelemetry:
        return self.vehicle.read()

    def statistics(self) -> dict:
        with self._state_lock:
            stats = {
                "state": self._state.value,
                "connection_attempts":
                    self._connection_attempts,
                "successful_connections":
                    self._successful_connections,
                "connection_losses":
                    self._connection_losses,
            }

        stats["telemetry"] = self.vehicle.statistics()
        stats["health"] = self.vehicle.health.statistics()

        return stats

    def _run(self) -> None:
        """Maintain the vehicle connection until stopped."""

        try:
            while not self._stop_event.is_set():

                self._set_state(ConnectionState.CONNECTING)

                with self._state_lock:
                    self._connection_attempts += 1

                try:
                    connected = self.vehicle.connect()

                except Exception:
                    logger.exception(
                        "Vehicle connection attempt failed"
                    )
                    connected = False

                if connected:
                    with self._state_lock:
                        self._successful_connections += 1

                    self._monitor_connection()

                if self._stop_event.is_set():
                    break

                self._set_state(ConnectionState.RECONNECTING)

                # Never open a new serial connection until
                # the previous polling worker has stopped.
                self.vehicle.disconnect()

                self._stop_event.wait(
                    self.reconnect_interval
                )

        except Exception:
            logger.exception(
                "Connection supervisor stopped unexpectedly"
            )

        finally:
            try:
                self.vehicle.disconnect()

            except Exception as error:
                self._cleanup_error = error

                logger.exception(
                    "Vehicle cleanup failed"
                )

            finally:
                self._set_state(
                    ConnectionState.DISCONNECTED
                )

    def _monitor_connection(self) -> None:
        """Monitor ECU health while physically connected."""

        while not self._stop_event.is_set():

            health_state = self.vehicle.health.state()

            connection_lost = (
                not self.vehicle.is_connected()
                or not self.vehicle.poller.is_running()
                or health_state == ConnectionState.DISCONNECTED
            )

            if connection_lost:
                with self._state_lock:
                    self._connection_losses += 1

                logger.warning(
                    "Vehicle communication lost"
                )

                self._set_state(
                    ConnectionState.RECONNECTING
                )

                return

            self._set_state(health_state)

            self._stop_event.wait(
                self.monitor_interval
            )
