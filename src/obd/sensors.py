from dataclasses import dataclass


@dataclass(frozen=True)
class SensorConfig:
    """Configuration for an individual vehicle sensor."""

    name: str
    command: str
    unit: str
    poll_interval: float
    stale_after: float
    value_kind: str = "numeric"


SENSORS = {
    "engine_rpm": SensorConfig(
        "engine_rpm", "RPM", "rpm", 0.5, 2.0
    ),
    "vehicle_speed_mph": SensorConfig(
        "vehicle_speed_mph", "SPEED", "mph", 0.5, 2.0
    ),
    "throttle_position_pct": SensorConfig(
        "throttle_position_pct", "THROTTLE_POS", "%", 2.0, 6.0
    ),
    "engine_load_pct": SensorConfig(
        "engine_load_pct", "ENGINE_LOAD", "%", 2.0, 6.0
    ),
    "manifold_pressure_kpa": SensorConfig(
        "manifold_pressure_kpa", "INTAKE_PRESSURE", "kPa", 2.0, 6.0
    ),
    "ignition_timing_deg": SensorConfig(
        "ignition_timing_deg", "TIMING_ADVANCE", "deg", 2.0, 6.0
    ),
    "coolant_temp_f": SensorConfig(
        "coolant_temp_f", "COOLANT_TEMP", "F", 5.0, 15.0
    ),
    "intake_temp_f": SensorConfig(
        "intake_temp_f", "INTAKE_TEMP", "F", 5.0, 15.0
    ),
    "battery_voltage": SensorConfig(
        "battery_voltage", "ELM_VOLTAGE", "V", 5.0, 15.0
    ),
}
