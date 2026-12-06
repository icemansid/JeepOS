from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from typing import Optional

from src.obd.diagnostics import (
    SensorValue,
    serialize_sensor_value,
)


class SensorStatus(StrEnum):
    FRESH = "fresh"
    STALE = "stale"
    UNAVAILABLE = "unavailable"
    UNSUPPORTED = "unsupported"


@dataclass
class SensorReading:
    """Individual sensor reading and communication statistics."""

    value: Optional[SensorValue] = None
    timestamp: Optional[datetime] = None
    supported: bool = True
    successful_requests: int = 0
    failed_requests: int = 0
    consecutive_failures: int = 0

    def update(self, value: SensorValue) -> None:
        """Store a successful sensor reading."""
        self.value = value
        self.timestamp = datetime.now(timezone.utc)
        self.successful_requests += 1
        self.consecutive_failures = 0

    def record_failure(self) -> None:
        """Record a failure without discarding the last valid value."""
        self.failed_requests += 1
        self.consecutive_failures += 1

    def age_seconds(self) -> Optional[float]:
        """Return the age of the last successful reading."""
        if self.timestamp is None:
            return None

        return (
            datetime.now(timezone.utc) - self.timestamp
        ).total_seconds()

    def status(self, max_age_seconds: float = 2.0) -> SensorStatus:
        """Determine the current sensor status."""
        if not self.supported:
            return SensorStatus.UNSUPPORTED

        if self.value is None or self.timestamp is None:
            return SensorStatus.UNAVAILABLE

        if self.age_seconds() > max_age_seconds:
            return SensorStatus.STALE

        return SensorStatus.FRESH

    def success_rate(self) -> Optional[float]:
        """Return the percentage of successful requests."""
        total = self.successful_requests + self.failed_requests

        if total == 0:
            return None

        return self.successful_requests / total * 100

    def as_dict(self) -> dict:
        return {
            "value": serialize_sensor_value(self.value),
            "timestamp": (
                self.timestamp.isoformat()
                if self.timestamp is not None
                else None
            ),
            "supported": self.supported,
            "successful_requests": self.successful_requests,
            "failed_requests": self.failed_requests,
            "consecutive_failures": self.consecutive_failures,
            "success_rate": self.success_rate(),
        }


@dataclass
class VehicleTelemetry:
    """
    Represents a snapshot of vehicle operating data.

    Temperatures: Fahrenheit
    Vehicle speed: Miles per hour
    Manifold pressure: Kilopascals (absolute)
    Ignition timing: Degrees
    """

    timestamp: datetime

    engine_rpm: Optional[float] = None
    vehicle_speed_mph: Optional[float] = None
    coolant_temp_f: Optional[float] = None
    intake_temp_f: Optional[float] = None
    throttle_position_pct: Optional[float] = None
    engine_load_pct: Optional[float] = None
    battery_voltage: Optional[float] = None
    manifold_pressure_kpa: Optional[float] = None
    ignition_timing_deg: Optional[float] = None

    sensors: dict[str, SensorReading] = field(
        default_factory=dict
    )

    @classmethod
    def empty(cls) -> "VehicleTelemetry":
        """Create an empty telemetry snapshot."""
        return cls(timestamp=datetime.now(timezone.utc))

    def age_seconds(self) -> float:
        """Return the age of this telemetry snapshot."""
        return (
            datetime.now(timezone.utc) - self.timestamp
        ).total_seconds()

    def is_stale(self, max_age_seconds: float = 2.0) -> bool:
        """Determine whether the telemetry snapshot is outdated."""
        return self.age_seconds() > max_age_seconds

    def as_dict(self) -> dict:
        """Return telemetry as a dictionary."""
        return {
            "timestamp": self.timestamp.isoformat(),
            "engine_rpm": self.engine_rpm,
            "vehicle_speed_mph": self.vehicle_speed_mph,
            "coolant_temp_f": self.coolant_temp_f,
            "intake_temp_f": self.intake_temp_f,
            "throttle_position_pct": self.throttle_position_pct,
            "engine_load_pct": self.engine_load_pct,
            "battery_voltage": self.battery_voltage,
            "manifold_pressure_kpa": self.manifold_pressure_kpa,
            "ignition_timing_deg": self.ignition_timing_deg,
            "sensors": {
                name: reading.as_dict()
                for name, reading in self.sensors.items()
            },
        }
