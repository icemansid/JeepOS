import math
import time
from datetime import datetime, timezone

from src.obd.telemetry import (
    VehicleTelemetry,
    SensorReading,
)
from src.obd.profiles import (
    DEFAULT_PROFILE,
    get_polling_profile,
)
from src.obd.simulated_diagnostics import (
    simulated_diagnostics,
)
from src.obd.source import VehicleDataSource


class SimulatedVehicle(VehicleDataSource):
    """Generates simulated Jeep telemetry."""

    def __init__(
        self,
        engine_running: bool = True,
        polling_profile: str = DEFAULT_PROFILE,
    ):
        self.polling_profile = polling_profile
        self.configs = get_polling_profile(polling_profile)
        self.engine_running = engine_running
        self.start_time = time.monotonic()
        self._connected = False

    def connect(self) -> bool:
        self.start_time = time.monotonic()
        self._connected = True
        return True

    def disconnect(self) -> None:
        self._connected = False

    def is_connected(self) -> bool:
        return self._connected

    def _diagnostic_readings(self, elapsed):
        if self.polling_profile == DEFAULT_PROFILE:
            return {}

        values = simulated_diagnostics(
            self.engine_running,
            elapsed,
        )

        now = datetime.now(timezone.utc)

        return {
            name: SensorReading(
                value=value,
                timestamp=now if value is not None else None,
            )
            for name, value in values.items()
            if name in self.configs
        }

    def read(self) -> VehicleTelemetry:

        if not self._connected:
            return VehicleTelemetry.empty()

        elapsed = time.monotonic() - self.start_time
        sensors = self._diagnostic_readings(elapsed)

        if not self.engine_running:
            return VehicleTelemetry(
                timestamp=datetime.now(timezone.utc),
                engine_rpm=0,
                vehicle_speed_mph=0,
                coolant_temp_f=75,
                intake_temp_f=75,
                throttle_position_pct=11.76,
                engine_load_pct=0,
                battery_voltage=12.5,
                manifold_pressure_kpa=94,
                ignition_timing_deg=0,
                sensors=sensors,
            )

        throttle = 10 + (8 * math.sin(elapsed / 5))

        rpm = 750 + (throttle * 75) + (
            100 * math.sin(elapsed / 3)
        )

        speed = max(0, (rpm - 750) / 90)
        coolant = min(195, 70 + (elapsed * 0.5))
        intake = 75 + (3 * math.sin(elapsed / 8))
        load = min(100, max(10, throttle * 2 + 8))
        voltage = 14.2 + (0.1 * math.sin(elapsed / 10))

        manifold = min(94, 30 + throttle * 1.5)
        timing = 12 + (8 * math.sin(elapsed / 4))

        return VehicleTelemetry(
            timestamp=datetime.now(timezone.utc),
            engine_rpm=round(rpm),
            vehicle_speed_mph=round(speed, 1),
            coolant_temp_f=round(coolant, 1),
            intake_temp_f=round(intake, 1),
            throttle_position_pct=round(throttle, 1),
            engine_load_pct=round(load, 1),
            battery_voltage=round(voltage, 2),
            manifold_pressure_kpa=round(manifold, 1),
            ignition_timing_deg=round(timing, 1),
            sensors=sensors,
        )
