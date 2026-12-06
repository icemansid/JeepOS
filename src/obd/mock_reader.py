import math
import random
import time

from typing import Optional

from src.obd.diagnostics import SensorValue
from src.obd.profiles import (
    FUEL_TRIM_SENSORS,
    STATUS_SENSORS,
    ESTIMATED_RESPONSE_SECONDS,
)
from src.obd.simulated_diagnostics import (
    simulated_diagnostics,
)

DIAGNOSTIC_NAMES = (
    frozenset(FUEL_TRIM_SENSORS)
    | frozenset(STATUS_SENSORS)
)


class MockSensorReader:
    """Simulated individual OBD-II sensor requests."""

    RESPONSE_TIMES = {
        "engine_rpm": 0.1294,
        "vehicle_speed_mph": 0.1214,
        "throttle_position_pct": 0.1102,
        "engine_load_pct": 0.0942,
        "coolant_temp_f": 0.0974,
        "intake_temp_f": 0.0942,
        "manifold_pressure_kpa": 0.0943,
        "ignition_timing_deg": 0.0959,
        "battery_voltage": 0.0158,
    }

    def __init__(
        self,
        failure_rate: float = 0.0,
        simulate_latency: bool = True,
        seed: Optional[int] = None,
    ):
        if not 0.0 <= failure_rate <= 1.0:
            raise ValueError(
                "Failure rate must be between 0 and 1"
            )

        self.failure_rate = failure_rate
        self.simulate_latency = simulate_latency

        self.engine_running = True
        self.connected = True

        self._random = random.Random(seed)
        self._start_time = time.monotonic()

    def __call__(self, name: str) -> Optional[SensorValue]:
        """Simulate an individual sensor request."""

        if (
            name not in self.RESPONSE_TIMES
            and name not in DIAGNOSTIC_NAMES
        ):
            raise KeyError(name)

        if self.simulate_latency:
            time.sleep(ESTIMATED_RESPONSE_SECONDS[name])

        if not self.connected:
            return None

        if self._random.random() < self.failure_rate:
            return None

        elapsed = time.monotonic() - self._start_time

        if name in DIAGNOSTIC_NAMES:
            return simulated_diagnostics(
                self.engine_running,
                elapsed,
            )[name]

        if not self.engine_running:
            values = {
                "engine_rpm": 0.0,
                "vehicle_speed_mph": 0.0,
                "throttle_position_pct": 11.76,
                "engine_load_pct": 0.0,
                "coolant_temp_f": 48.2,
                "intake_temp_f": 48.2,
                "manifold_pressure_kpa": 94.0,
                "ignition_timing_deg": 0.0,
                "battery_voltage": 12.1,
            }

            return values[name]

        throttle = 20 + 8 * math.sin(elapsed / 5)
        rpm = 750 + (throttle - 11.76) * 100

        values = {
            "engine_rpm": round(rpm),
            "vehicle_speed_mph": round(
                max(0, (rpm - 750) / 90), 1
            ),
            "throttle_position_pct": round(throttle, 2),
            "engine_load_pct": round(throttle * 1.5, 1),
            "coolant_temp_f": round(
                min(195, 48.2 + elapsed * 0.5), 1
            ),
            "intake_temp_f": round(
                48.2 + 3 * math.sin(elapsed / 8), 1
            ),
            "manifold_pressure_kpa": round(
                40 + 10 * math.sin(elapsed / 5), 1
            ),
            "ignition_timing_deg": round(
                10 + 6 * math.sin(elapsed / 4), 1
            ),
            "battery_voltage": round(
                14.4 + 0.1 * math.sin(elapsed / 10), 2
            ),
        }

        return values[name]
