import math
import time
from datetime import datetime, timezone

from src.obd.telemetry import VehicleTelemetry


class SimulatedVehicle:
    """
    Generates simulated Jeep telemetry for display development.

    This is test data only; it does not communicate with the vehicle.
    """

    def __init__(self, engine_running: bool = True):
        self.engine_running = engine_running
        self.start_time = time.monotonic()

    def read(self) -> VehicleTelemetry:
        """Generate and return a simulated telemetry snapshot."""

        elapsed = time.monotonic() - self.start_time

        if not self.engine_running:
            return VehicleTelemetry(
                timestamp=datetime.now(timezone.utc),
                engine_rpm=0,
                vehicle_speed_mph=0,
                coolant_temp_f=None,
                intake_temp_f=75,
                throttle_position_pct=0,
                engine_load_pct=0,
                battery_voltage=12.5,
            )

        # Simulated throttle movement.
        throttle = 10 + (8 * math.sin(elapsed / 5))

        # Simulated engine RPM.
        rpm = 750 + (throttle * 75) + (100 * math.sin(elapsed / 3))

        # Simulated vehicle speed.
        speed = max(0, (rpm - 750) / 90)

        # Gradual engine warm-up.
        coolant = min(195, 70 + (elapsed * 0.5))

        # Intake temperature fluctuations.
        intake = 75 + (3 * math.sin(elapsed / 8))

        # Simulated engine load.
        load = min(100, max(10, throttle * 2 + 8))

        # Typical charging voltage.
        voltage = 14.2 + (0.1 * math.sin(elapsed / 10))

        return VehicleTelemetry(
            timestamp=datetime.now(timezone.utc),
            engine_rpm=round(rpm),
            vehicle_speed_mph=round(speed, 1),
            coolant_temp_f=round(coolant, 1),
            intake_temp_f=round(intake, 1),
            throttle_position_pct=round(throttle, 1),
            engine_load_pct=round(load, 1),
            battery_voltage=round(voltage, 2),
        )
