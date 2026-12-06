import logging
from typing import Optional

import obd

from src.obd.adapter import AdapterDiscoveryError, resolve_port
from src.obd.cache import TelemetryCache
from src.obd.capabilities import (
    discover_sensor_capabilities,
)
from src.obd.connectivity import (
    adapter_connected,
    verify_ecu,
)
from src.obd.health import ConnectionHealth
from src.obd.diagnostics import (
    SensorValue,
    decode_diagnostic_value,
)
from src.obd.poller import SensorPoller
from src.obd.sensors import SENSORS
from src.obd.profiles import (
    DEFAULT_PROFILE,
    get_polling_profile,
)
from src.obd.source import VehicleDataSource
from src.obd.telemetry import VehicleTelemetry
from src.obd.trouble_codes import (
    read_trouble_codes,
    status_report,
)


logger = logging.getLogger(__name__)


DEFAULT_PORT = None


class OBDVehicle(VehicleDataSource):
    """Physical OBD-II vehicle telemetry source."""

    UNITS = {
        "engine_rpm": "rpm",
        "vehicle_speed_mph": "mph",
        "coolant_temp_f": "degF",
        "intake_temp_f": "degF",
        "throttle_position_pct": "percent",
        "engine_load_pct": "percent",
        "battery_voltage": "volt",
        "manifold_pressure_kpa": "kilopascal",
        "ignition_timing_deg": "degree",
        "short_fuel_trim_1_pct": "percent",
        "long_fuel_trim_1_pct": "percent",
        "short_fuel_trim_2_pct": "percent",
        "long_fuel_trim_2_pct": "percent",
    }

    def __init__(
        self,
        port: Optional[str] = DEFAULT_PORT,
        baudrate: int = 115200,
        protocol: str = "2",
        timeout: float = 2.0,
        polling_profile: str = DEFAULT_PROFILE,
    ):
        self.port = port
        self.baudrate = baudrate
        self.protocol = protocol
        self.timeout = timeout

        self._connection = None
        self._ecu_verified = False
        self._serial_cleanup_error = None

        self.polling_profile = polling_profile
        self.configs = get_polling_profile(polling_profile)
        self.cache = TelemetryCache(self.configs)
        self.health = ConnectionHealth()

        self.poller = SensorPoller(
            self.cache,
            self._read_sensor,
        )

    def connect(self) -> bool:
        """Establish a verified ECU connection."""

        return self._initialize_connection()

    def connect_adapter(self) -> bool:
        """Connect with or without verified ECU communication."""

        return self._initialize_connection(
            allow_adapter_only=True,
            recovering=True,
        )

    def _initialize_connection(
        self,
        allow_adapter_only: bool = False,
        recovering: bool = False,
    ) -> bool:
        """Initialize the serial connection and polling."""

        if self._serial_cleanup_error is not None:
            raise RuntimeError(
                "Previous serial cleanup failed"
            ) from self._serial_cleanup_error

        if self.is_connected():
            return True

        if self.poller.is_running():
            return (
                allow_adapter_only
                and self.is_adapter_connected()
            )

        self.disconnect()

        if recovering:
            self.cache.reset_for_recovery()
            self.health.reset_for_recovery()
        else:
            self.cache.reset()
            self.health.reset()

        try:
            selected_port = resolve_port(self.port)

            logger.info("Using OBD-II adapter: %s", selected_port)

            self._connection = obd.OBD(
                portstr=selected_port,
                baudrate=self.baudrate,
                protocol=self.protocol,
                fast=False,
                timeout=self.timeout,
            )

            if not adapter_connected(self._connection):
                logger.warning(
                    "Unable to establish adapter communication"
                )

                self.disconnect()
                return False

            bitmap = verify_ecu(self._connection)

            if bitmap is None:
                logger.warning(
                    "Adapter connected, but ECU communication "
                    "could not be verified"
                )

                if (
                    allow_adapter_only
                    and self.is_adapter_connected()
                ):
                    self.cache.set_supported(
                        "battery_voltage",
                        True,
                    )

                    self.poller.set_enabled_sensors(
                        {"battery_voltage"}
                    )

                    if recovering:
                        self.health.reset_for_recovery()
                    else:
                        self.health.reset()

                    self.poller.start()

                    logger.info(
                        "Adapter-only polling started"
                    )

                    return True

                self.disconnect()
                return False

            logger.debug(
                "Verified ECU PID bitmap: %s",
                bitmap,
            )

            logger.info(
                "Connected using %s",
                self._connection.protocol_name(),
            )

            capabilities = discover_sensor_capabilities(
                self._connection,
                bitmap,
                configs=self.configs,
            )

            for name, supported in capabilities.items():
                self.cache.set_supported(
                    name,
                    supported,
                )

            logger.info(
                "Verified sensor capabilities: %d/%d supported",
                sum(capabilities.values()),
                len(capabilities),
            )

            if recovering:
                self.health.reset_for_recovery()
            else:
                self.health.reset()

            self._ecu_verified = True
            self.poller.enable_all_sensors()
            self.poller.start()

            return True

        except AdapterDiscoveryError as error:
            logger.warning("%s", error)
            return False

        except Exception:
            logger.exception(
                "OBD-II connection failed"
            )

            self.disconnect()

            if self._serial_cleanup_error is not None:
                raise

            return False

    def recover_ecu(self) -> bool:
        """Reinitialize serial communication and verify the ECU.

        Called exclusively by the connection lifecycle owner.
        Return True only when ECU communication is verified.
        Retain adapter-only polling when recovery is unsuccessful
        but the adapter remains available.
        """

        logger.info("Attempting ECU communication recovery")

        # Disconnect joins the polling worker before closing
        # the serial connection. Never bypass that protection.
        self.disconnect()

        initialized = self._initialize_connection(
            allow_adapter_only=True,
            recovering=True,
        )

        recovered = initialized and self.is_connected()

        if recovered:
            logger.info("ECU communication recovered")
        elif initialized:
            logger.debug("ECU remains unavailable")

        return recovered

    def enter_adapter_only_mode(self) -> bool:
        """Suspend ECU polling while retaining adapter access.

        Called exclusively by the connection lifecycle owner.
        """

        if not self.poller.stop(
            timeout=max(5.0, self.timeout + 2.0)
        ):
            raise RuntimeError(
                "Polling worker did not stop; "
                "adapter transition aborted"
            )

        self._ecu_verified = False

        self.cache.reset_for_recovery()
        self.health.reset_for_recovery()

        if not self.is_adapter_connected():
            self.disconnect()
            return False

        self.cache.set_supported(
            "battery_voltage",
            True,
        )

        self.poller.set_enabled_sensors(
            {"battery_voltage"}
        )

        try:
            self.poller.start()
        except Exception:
            self.disconnect()
            raise

        logger.info("Transitioned to adapter-only polling")

        return True

    def disconnect(self) -> None:
        """Stop polling and close the serial connection."""

        if not self.poller.stop(
            timeout=max(5.0, self.timeout + 2.0)
        ):
            raise RuntimeError(
                "Polling worker did not stop; "
                "serial connection remains open"
            )

        self._ecu_verified = False

        if self._connection is not None:
            try:
                self._connection.close()

            except Exception as error:
                self._serial_cleanup_error = error
                raise

            finally:
                self._connection = None

    def invalidate_transport_readings(self) -> None:
        """Invalidate all readings after transport loss."""

        if self.poller.is_running():
            raise RuntimeError(
                "Cannot invalidate an active polling session"
            )

        self.cache.reset_for_recovery(
            preserve_battery=False
        )

        self.health.reset_for_recovery()

    def is_adapter_connected(self) -> bool:
        """Return whether the OBD-II adapter is connected."""

        return adapter_connected(self._connection)

    def is_connected(self) -> bool:
        """Return the verified ECU connection status."""

        return (
            self._ecu_verified
            and self._connection is not None
            and self._connection.is_connected()
        )

    def _read_sensor(
        self,
        name: str,
    ) -> Optional[SensorValue]:
        """Request, convert and monitor an individual sensor."""

        from math import isfinite

        ecu_request = name != "battery_voltage"
        health_request = ecu_request and name in SENSORS

        try:
            connected = (
                self.is_connected()
                if ecu_request
                else self.is_adapter_connected()
            )

            if not connected:
                if health_request:
                    self.health.record_failure()
                return None

            if not self.cache.get_sensor(name).supported:
                return None

            config = self.configs[name]
            command = obd.commands[config.command]

            response = self._connection.query(command)

            if response.is_null():
                if health_request:
                    self.health.record_failure()
                return None

            if config.value_kind != "numeric":
                return decode_diagnostic_value(
                    config.value_kind,
                    response.value,
                )

            converted = response.value.to(
                self.UNITS[name]
            )

            value = float(converted.magnitude)

            if not isfinite(value):
                if health_request:
                    self.health.record_failure()
                return None

            if health_request:
                self.health.record_success()

            return value

        except Exception:
            if health_request:
                self.health.record_failure()
            raise

    def scan_oxygen(
        self,
        duration=15.0,
        stop_requested=None,
    ):
        """Capture oxygen data with exclusive serial ownership."""

        from src.obd.oxygen_reader import capture_oxygen

        from src.obd.oxygen_trace import (
            OxygenCapture,
            timestamp,
            validate_duration,
        )

        duration = validate_duration(duration)

        def unavailable(detail):

            return OxygenCapture(
                timestamp(),
                "obd",
                "unavailable",
                0.0,
                detail=detail,
            )

        if not self.is_connected():

            return unavailable(
                "ECU communication not verified"
            )

        if not self.poller.is_running():

            return unavailable(
                "Telemetry polling worker unavailable"
            )

        if stop_requested is not None and stop_requested():

            return unavailable(
                "Capture cancelled"
            )

        if not self.poller.stop(
            timeout=max(5.0, self.timeout + 2.0)
        ):

            raise RuntimeError(
                "Polling worker did not stop; "
                "oxygen sensor capture blocked"
            )

        try:

            return capture_oxygen(
                self._connection,
                duration=duration,
                stop_requested=stop_requested,
            )

        finally:

            self.health.reset_for_recovery()
            self.poller.start()

    def scan_freeze_frame(self, stop_requested=None):
        """Read stored freeze-frame data with exclusive ownership."""

        from src.obd.freeze_frame_reader import (
            read_freeze_frame,
            status_report,
        )

        if not self.is_connected():

            return status_report(
                "unavailable",
                "ECU communication not verified",
            )

        if not self.poller.is_running():

            return status_report(
                "unavailable",
                "Telemetry polling worker unavailable",
            )

        if stop_requested is not None and stop_requested():

            return status_report(
                "unavailable",
                "Freeze-frame request cancelled",
            )

        if not self.poller.stop(
            timeout=max(5.0, self.timeout + 2.0)
        ):

            raise RuntimeError(
                "Polling worker did not stop; "
                "freeze-frame request blocked"
            )

        try:

            return read_freeze_frame(
                self._connection,
                stop_requested=stop_requested,
            )

        finally:

            self.health.reset_for_recovery()
            self.poller.start()

    def scan_trouble_codes(self):
        """Scan DTCs exclusively on the lifecycle owner thread."""

        if not self.is_connected():
            return status_report(
                "unavailable",
                "ECU communication unavailable",
            )

        if not self.poller.is_running():
            return status_report(
                "unavailable",
                "Polling worker unavailable",
            )

        if not self.poller.stop(
            timeout=max(5.0, self.timeout + 2.0)
        ):
            raise RuntimeError(
                "Polling worker did not stop; "
                "diagnostic scan aborted"
            )

        try:
            logger.info("Starting read-only trouble-code scan")

            return read_trouble_codes(
                self._connection
            )

        finally:
            self.poller.start()

            logger.info(
                "Telemetry polling resumed after diagnostic scan"
            )

    def read(self) -> VehicleTelemetry:
        """Return the latest cached telemetry snapshot."""

        return self.cache.snapshot()

    def statistics(self) -> dict:
        """Return polling communication statistics."""

        return self.cache.statistics()
