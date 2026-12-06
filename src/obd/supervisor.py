import logging
from concurrent.futures import Future
from math import isfinite
from time import monotonic

from threading import Event, Lock, Thread

from src.obd.health import ConnectionState
from src.obd.source import VehicleDataSource
from src.obd.telemetry import VehicleTelemetry
from src.obd.vehicle import OBDVehicle
from src.obd.trouble_codes import status_report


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
        self._freeze_frame_lock = Lock()
        self._freeze_frame_request = None
        self._lifecycle_lock = Lock()
        self._thread = None
        self._cleanup_error = None
        self._dtc_lock = Lock()
        self._dtc_future = None

        self._state = ConnectionState.DISCONNECTED
        self._connection_attempts = 0
        self._successful_connections = 0
        self._connection_losses = 0
        self._adapter_connection_attempts = 0
        self._successful_adapter_connections = 0
        self._adapter_connection_losses = 0
        self._ecu_recovery_attempts = 0
        self._successful_ecu_recoveries = 0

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

    def request_freeze_frame(self):
        """Queue a read-only scan on the supervisor thread."""

        from concurrent.futures import Future
        from src.obd.freeze_frame_reader import status_report

        with self._freeze_frame_lock:

            if (
                not self.is_running()
                or self._stop_event.is_set()
                or self.state() != ConnectionState.CONNECTED
            ):

                result = Future()

                result.set_result(
                    status_report(
                        "unavailable",
                        "Verified ECU connection required",
                    )
                )

                return result

            if (
                self._freeze_frame_request is not None
                and not self._freeze_frame_request.done()
            ):

                return self._freeze_frame_request

            self._freeze_frame_request = Future()

            return self._freeze_frame_request

    def _service_freeze_frame_request(self):
        """Execute queued scans using exclusive serial ownership."""

        from src.obd.freeze_frame_reader import status_report

        with self._freeze_frame_lock:

            request = self._freeze_frame_request

            if request is None:

                return

            if not request.set_running_or_notify_cancel():

                self._freeze_frame_request = None

                return

        try:

            if (
                self._stop_event.is_set()
                or self.state() != ConnectionState.CONNECTED
            ):

                report = status_report(
                    "unavailable",
                    "Connection interrupted",
                )

            else:

                report = self.vehicle.scan_freeze_frame(
                    stop_requested=self._stop_event.is_set
                )

        except Exception:

            request.set_result(
                status_report(
                    "error",
                    "Freeze-frame scan failed",
                )
            )

            raise

        else:

            request.set_result(report)

        finally:

            with self._freeze_frame_lock:

                if self._freeze_frame_request is request:

                    self._freeze_frame_request = None

    def _finish_pending_freeze_frame_request(self):
        """Cancel requests that cannot be serviced."""

        from src.obd.freeze_frame_reader import status_report

        with self._freeze_frame_lock:

            request = self._freeze_frame_request
            self._freeze_frame_request = None

        if (
            request is not None
            and request.set_running_or_notify_cancel()
        ):

            request.set_result(
                status_report(
                    "unavailable",
                    "Connection interrupted or stopped",
                )
            )

    def request_trouble_codes(self):
        """Queue one diagnostic scan without blocking the UI."""

        with self._dtc_lock:

            if (
                not self.is_running()
                or self._stop_event.is_set()
                or self.state() != ConnectionState.CONNECTED
            ):
                future = Future()

                future.set_result(
                    status_report(
                        "unavailable",
                        "Verified ECU connection required",
                    )
                )

                return future

            if (
                self._dtc_future is not None
                and not self._dtc_future.done()
            ):
                return self._dtc_future

            self._dtc_future = Future()

            return self._dtc_future

    def _service_dtc_request(self):
        """Process queued diagnostics on the lifecycle owner."""

        with self._dtc_lock:
            future = self._dtc_future

        if future is None or future.done():
            return

        if not future.set_running_or_notify_cancel():
            return

        if (
            self._stop_event.is_set()
            or self.state() != ConnectionState.CONNECTED
        ):
            future.set_result(
                status_report(
                    "unavailable",
                    "ECU connection unavailable",
                )
            )

            return

        try:
            report = self.vehicle.scan_trouble_codes()

        except Exception as error:
            future.set_result(
                status_report(
                    "error",
                    str(error),
                )
            )

            # Ownership and polling failures must be handled
            # by the existing supervisor cleanup procedure.
            raise

        else:
            future.set_result(report)

    def _finish_pending_dtc_request(self):
        """Resolve any queued scan during supervisor shutdown."""

        with self._dtc_lock:
            future = self._dtc_future

        if future is None or future.done():
            return

        if future.running():
            return

        if future.set_running_or_notify_cancel():
            future.set_result(
                status_report(
                    "unavailable",
                    "Connection supervisor stopped",
                )
            )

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
                "adapter_connection_attempts":
                    self._adapter_connection_attempts,
                "successful_adapter_connections":
                    self._successful_adapter_connections,
                "adapter_connection_losses":
                    self._adapter_connection_losses,
                "ecu_recovery_attempts":
                    self._ecu_recovery_attempts,
                "successful_ecu_recoveries":
                    self._successful_ecu_recoveries,
            }

        stats["telemetry"] = self.vehicle.statistics()
        stats["health"] = self.vehicle.health.statistics()

        return stats

    def _record_attempt(self, recovery=False):
        with self._state_lock:
            self._connection_attempts += 1
            self._adapter_connection_attempts += 1

            if recovery:
                self._ecu_recovery_attempts += 1

    def _record_connection(self, ecu_verified, recovery=False):
        with self._state_lock:
            self._successful_adapter_connections += 1

            if ecu_verified:
                self._successful_connections += 1

                if recovery:
                    self._successful_ecu_recoveries += 1

    def _record_loss(self, ecu=False, adapter=False):
        with self._state_lock:
            if ecu:
                self._connection_losses += 1

            if adapter:
                self._adapter_connection_losses += 1

    def _release_transport(self):
        """Release serial ownership before invalidating data."""

        self._finish_pending_dtc_request()
        self._finish_pending_freeze_frame_request()

        self.vehicle.disconnect()
        self.vehicle.invalidate_transport_readings()

    def _run(self) -> None:
        """Maintain independent adapter and ECU connectivity."""

        try:
            while not self._stop_event.is_set():

                self._set_state(
                    ConnectionState.CONNECTING
                )

                self._record_attempt()

                initialized = self.vehicle.connect_adapter()

                if self._stop_event.is_set():
                    break

                if initialized:
                    ecu_active = self.vehicle.is_connected()

                    self._record_connection(ecu_active)

                    self._monitor_connection(
                        ecu_active
                    )

                if self._stop_event.is_set():
                    break

                self._set_state(
                    ConnectionState.RECONNECTING
                )

                self._release_transport()

                self._stop_event.wait(
                    self.reconnect_interval
                )

        except Exception as error:
            self._cleanup_error = error

            logger.exception(
                "Connection supervisor stopped unexpectedly"
            )

        finally:
            self._stop_event.set()
            self._finish_pending_dtc_request()
            self._finish_pending_freeze_frame_request()
            try:
                self._release_transport()

            except Exception as error:
                if self._cleanup_error is None:
                    self._cleanup_error = error

                logger.exception(
                    "Vehicle cleanup failed"
                )

            finally:
                self._set_state(
                    ConnectionState.DISCONNECTED
                )

    def _monitor_connection(self, ecu_active) -> None:
        """Monitor the adapter and recover ECU communication."""

        next_retry = (
            monotonic() + self.reconnect_interval
        )

        while not self._stop_event.is_set():

            adapter_active = (
                self.vehicle.is_adapter_connected()
            )

            if (
                not adapter_active
                or not self.vehicle.poller.is_running()
            ):
                self._record_loss(
                    ecu=ecu_active,
                    adapter=not adapter_active,
                )

                logger.warning(
                    "Adapter or polling worker unavailable"
                )

                return

            if ecu_active:
                health_state = self.vehicle.health.state()

                if (
                    not self.vehicle.is_connected()
                    or health_state
                    == ConnectionState.DISCONNECTED
                ):
                    self._record_loss(ecu=True)

                    logger.warning(
                        "ECU communication lost"
                    )

                    self._set_state(
                        ConnectionState.RECONNECTING
                    )

                    self._finish_pending_dtc_request()
                    self._finish_pending_freeze_frame_request()

                    if not self.vehicle.enter_adapter_only_mode():
                        if not self.vehicle.is_adapter_connected():
                            self._record_loss(adapter=True)

                        return

                    ecu_active = False

                    next_retry = (
                        monotonic()
                        + self.reconnect_interval
                    )

                    self._set_state(
                        ConnectionState.ADAPTER_ONLY
                    )

                else:
                    self._set_state(health_state)

            else:
                self._set_state(
                    ConnectionState.ADAPTER_ONLY
                )

                if monotonic() >= next_retry:

                    self._set_state(
                        ConnectionState.RECONNECTING
                    )

                    self._record_attempt(recovery=True)

                    recovered = self.vehicle.recover_ecu()

                    if self._stop_event.is_set():
                        break

                    if not self.vehicle.is_adapter_connected():
                        self._record_loss(adapter=True)
                        return

                    if not self.vehicle.poller.is_running():
                        return

                    ecu_active = (
                        recovered
                        and self.vehicle.is_connected()
                    )

                    self._record_connection(
                        ecu_active,
                        recovery=True,
                    )

                    if ecu_active:
                        self._set_state(
                            ConnectionState.CONNECTING
                        )
                    else:
                        self._set_state(
                            ConnectionState.ADAPTER_ONLY
                        )

                    next_retry = (
                        monotonic()
                        + self.reconnect_interval
                    )

            self._service_dtc_request()
            self._service_freeze_frame_request()

            self._stop_event.wait(
                self.monitor_interval
            )
