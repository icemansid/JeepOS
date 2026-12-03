
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional


@dataclass
class VehicleTelemetry:
    """
    Represents a snapshot of vehicle operating data.

    All temperatures are stored in Fahrenheit.
    Vehicle speed is stored in miles per hour.
    """

    timestamp: datetime

    engine_rpm: Optional[float] = None
    vehicle_speed_mph: Optional[float] = None
    coolant_temp_f: Optional[float] = None
    intake_temp_f: Optional[float] = None
    throttle_position_pct: Optional[float] = None
    engine_load_pct: Optional[float] = None
    battery_voltage: Optional[float] = None

    @classmethod
    def empty(cls) -> "VehicleTelemetry":
        """Create an empty telemetry snapshot."""
        return cls(timestamp=datetime.now(timezone.utc))

    def age_seconds(self) -> float:
        """Return the age of this telemetry snapshot."""
        now = datetime.now(timezone.utc)
        return (now - self.timestamp).total_seconds()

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
        }
