"""Synthetic diagnostic values for offline development."""

import math

from src.obd.diagnostics import (
    ECUStatus,
    FuelSystemStatus,
    ReadinessMonitor,
)


def simulated_diagnostics(engine_running, elapsed):
    """Generate illustrative diagnostic values."""

    if engine_running:

        trims = {
            "short_fuel_trim_1_pct": round(
                1.0 + 2.0 * math.sin(elapsed / 5), 2
            ),
            "long_fuel_trim_1_pct": 7.8125,
            "short_fuel_trim_2_pct": round(
                0.5 + 1.5 * math.sin(elapsed / 6), 2
            ),
            "long_fuel_trim_2_pct": 3.90625,
        }

        fuel = FuelSystemStatus(
            system_1="Closed loop",
            system_2="Closed loop",
        )

    else:

        trims = {
            "short_fuel_trim_1_pct": 0.0,
            "long_fuel_trim_1_pct": 0.0,
            "short_fuel_trim_2_pct": 0.0,
            "long_fuel_trim_2_pct": 0.0,
        }

        fuel = None

    monitors = (
        ReadinessMonitor(
            "MISFIRE_MONITORING", True, True
        ),
        ReadinessMonitor(
            "FUEL_SYSTEM_MONITORING", True, True
        ),
        ReadinessMonitor(
            "COMPONENT_MONITORING", True, True
        ),
        ReadinessMonitor(
            "CATALYST_MONITORING", True, True
        ),
        ReadinessMonitor(
            "EVAPORATIVE_SYSTEM_MONITORING", True, False
        ),
        ReadinessMonitor(
            "OXYGEN_SENSOR_MONITORING", True, True
        ),
        ReadinessMonitor(
            "OXYGEN_SENSOR_HEATER_MONITORING", True, True
        ),
        ReadinessMonitor(
            "HEATED_CATALYST_MONITORING", False, None
        ),
    )

    return {
        **trims,
        "fuel_system_status": fuel,
        "ecu_status": ECUStatus(
            mil=False,
            dtc_count=0,
            ignition_type="spark",
            monitors=monitors,
        ),
    }
