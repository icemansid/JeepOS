from copy import deepcopy
from datetime import datetime, timezone
from threading import RLock
from src.obd.diagnostics import (
    SensorValue,
    valid_sensor_value,
)
from types import MappingProxyType

from src.obd.sensors import SENSORS
from src.obd.telemetry import (
    SensorReading,
    SensorStatus,
    VehicleTelemetry,
)


class TelemetryCache:
    """Thread-safe storage for vehicle telemetry."""

    def __init__(self, configs=None):
        self._lock = RLock()
        self.configs = MappingProxyType(
            dict(SENSORS if configs is None else configs)
        )

        self._sensors = {
            name: SensorReading()
            for name in self.configs
        }

    def update(self, name: str, value: SensorValue) -> None:
        """Store a successful sensor reading."""

        with self._lock:
            sensor = self._sensors[name]

            if not sensor.supported:
                return

            if not valid_sensor_value(
                self.configs[name].value_kind,
                value,
            ):
                sensor.record_failure()
                return

            sensor.update(value)

    def record_failure(self, name: str) -> None:
        """Record a failed sensor request."""

        with self._lock:
            sensor = self._sensors[name]

            if sensor.supported:
                sensor.record_failure()

    def set_supported(
        self,
        name: str,
        supported: bool,
    ) -> None:
        """Set whether a sensor is supported."""

        with self._lock:
            sensor = self._sensors[name]
            sensor.supported = supported

            if not supported:
                sensor.value = None
                sensor.timestamp = None

    def get_sensor(self, name: str) -> SensorReading:
        """Return an independent copy of a sensor."""

        with self._lock:
            return deepcopy(self._sensors[name])

    def get_status(self, name: str) -> SensorStatus:
        """Return sensor status using its configured threshold."""

        with self._lock:
            return self._sensors[name].status(
                max_age_seconds=self.configs[name].stale_after
            )

    def snapshot(self) -> VehicleTelemetry:
        """Return an independent vehicle telemetry snapshot."""

        with self._lock:
            sensors = deepcopy(self._sensors)

            values = {
                name: sensor.value
                for name, sensor in sensors.items()
                if name in SENSORS
            }

            timestamps = [
                sensor.timestamp
                for sensor in sensors.values()
                if sensor.timestamp is not None
            ]

            timestamp = (
                max(timestamps)
                if timestamps
                else datetime.now(timezone.utc)
            )

            return VehicleTelemetry(
                timestamp=timestamp,
                sensors=sensors,
                **values,
            )

    def reset(self) -> None:
        """Clear all readings while retaining support information."""

        with self._lock:
            self._sensors = {
                name: SensorReading(
                    supported=sensor.supported
                )
                for name, sensor in self._sensors.items()
            }

    def reset_for_recovery(
        self,
        preserve_battery: bool = True,
    ) -> None:
        """Invalidate readings while preserving statistics."""

        with self._lock:
            for name, sensor in self._sensors.items():
                if (
                    preserve_battery
                    and name == "battery_voltage"
                ):
                    continue

                sensor.value = None
                sensor.timestamp = None
                sensor.consecutive_failures = 0

    def statistics(self) -> dict:
        """Return aggregate communication statistics."""

        with self._lock:
            successful = sum(
                sensor.successful_requests
                for sensor in self._sensors.values()
            )

            failed = sum(
                sensor.failed_requests
                for sensor in self._sensors.values()
            )

            total = successful + failed

            return {
                "successful_requests": successful,
                "failed_requests": failed,
                "total_requests": total,
                "success_rate": (
                    successful / total * 100
                    if total
                    else None
                ),
                "supported_sensors": sum(
                    sensor.supported
                    for sensor in self._sensors.values()
                ),
                "configured_sensors": len(self._sensors),
            }
