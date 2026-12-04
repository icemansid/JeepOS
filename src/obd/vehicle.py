import logging
from typing import Optional

import obd

from src.obd.adapter import AdapterDiscoveryError, resolve_port
from src.obd.cache import TelemetryCache
from src.obd.health import ConnectionHealth
from src.obd.poller import SensorPoller
from src.obd.sensors import SENSORS
from src.obd.source import VehicleDataSource
from src.obd.telemetry import VehicleTelemetry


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
    }

    def __init__(
        self,
        port: Optional[str] = DEFAULT_PORT,
        baudrate: int = 115200,
        protocol: str = "2",
        timeout: float = 2.0,
    ):
        self.port = port
        self.baudrate = baudrate
        self.protocol = protocol
        self.timeout = timeout

        self._connection = None

        self.cache = TelemetryCache()
        self.health = ConnectionHealth()

        self.poller = SensorPoller(
            self.cache,
            self._read_sensor,
        )

    def connect(self) -> bool:
        """Connect to the vehicle and start polling."""

        if self.is_connected():
            return True

        if self.poller.is_running():
            return False

        self.disconnect()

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

            if not self._connection.is_connected():
                logger.warning(
                    "Unable to establish vehicle communication"
                )

                self.disconnect()
                return False

            logger.info(
                "Connected using %s",
                self._connection.protocol_name(),
            )

            for name, config in SENSORS.items():
                command = obd.commands[config.command]

                supported = self._connection.supports(
                    command
                )

                self.cache.set_supported(
                    name,
                    supported,
                )

            self.health.reset()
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

            return False

    def disconnect(self) -> None:
        """Stop polling and close the serial connection."""

        if not self.poller.stop(
            timeout=max(5.0, self.timeout + 2.0)
        ):
            raise RuntimeError(
                "Polling worker did not stop; "
                "serial connection remains open"
            )

        if self._connection is not None:
            try:
                self._connection.close()

            finally:
                self._connection = None

    def is_connected(self) -> bool:
        """Return the library-reported connection status."""

        return (
            self._connection is not None
            and self._connection.is_connected()
        )

    def _read_sensor(
        self,
        name: str,
    ) -> Optional[float]:
        """Request, convert and monitor an individual sensor."""

        from math import isfinite

        ecu_request = name != "battery_voltage"

        try:
            if not self.is_connected():
                if ecu_request:
                    self.health.record_failure()
                return None

            config = SENSORS[name]
            command = obd.commands[config.command]

            response = self._connection.query(command)

            if response.is_null():
                if ecu_request:
                    self.health.record_failure()
                return None

            converted = response.value.to(
                self.UNITS[name]
            )

            value = float(converted.magnitude)

            if not isfinite(value):
                if ecu_request:
                    self.health.record_failure()
                return None

            if ecu_request:
                self.health.record_success()

            return value

        except Exception:
            if ecu_request:
                self.health.record_failure()
            raise

    def read(self) -> VehicleTelemetry:
        """Return the latest cached telemetry snapshot."""

        return self.cache.snapshot()

    def statistics(self) -> dict:
        """Return polling communication statistics."""

        return self.cache.statistics()
