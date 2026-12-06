"""Named, immutable JeepOS polling configurations."""

from types import MappingProxyType

from src.obd.sensors import SENSORS, SensorConfig


FUEL_TRIM_SENSORS = MappingProxyType({
    "short_fuel_trim_1_pct": SensorConfig(
        "short_fuel_trim_1_pct",
        "SHORT_FUEL_TRIM_1",
        "%",
        10.0,
        30.0,
    ),
    "long_fuel_trim_1_pct": SensorConfig(
        "long_fuel_trim_1_pct",
        "LONG_FUEL_TRIM_1",
        "%",
        10.0,
        30.0,
    ),
    "short_fuel_trim_2_pct": SensorConfig(
        "short_fuel_trim_2_pct",
        "SHORT_FUEL_TRIM_2",
        "%",
        10.0,
        30.0,
    ),
    "long_fuel_trim_2_pct": SensorConfig(
        "long_fuel_trim_2_pct",
        "LONG_FUEL_TRIM_2",
        "%",
        10.0,
        30.0,
    ),
})


STATUS_SENSORS = MappingProxyType({
    "fuel_system_status": SensorConfig(
        "fuel_system_status",
        "FUEL_STATUS",
        "",
        10.0,
        30.0,
        "fuel_status",
    ),
    "ecu_status": SensorConfig(
        "ecu_status",
        "STATUS",
        "",
        10.0,
        30.0,
        "ecu_status",
    ),
})


POLLING_PROFILES = MappingProxyType({
    "standard": MappingProxyType(dict(SENSORS)),
    "diagnostics": MappingProxyType({
        **SENSORS,
        **FUEL_TRIM_SENSORS,
        **STATUS_SENSORS,
    }),
})


DEFAULT_PROFILE = "standard"


def get_polling_profile(name=DEFAULT_PROFILE):
    """Return an immutable sensor configuration."""

    if name not in POLLING_PROFILES:
        raise ValueError(
            f"Unknown polling profile: {name}"
        )

    configs = POLLING_PROFILES[name]
    validate_polling_capacity(configs)
    return configs


def nominal_request_rate(name=DEFAULT_PROFILE):
    """Calculate scheduled requests per second."""

    return sum(
        1.0 / config.poll_interval
        for config in get_polling_profile(name).values()
    )


# Recorded standard response-time estimates.
# Diagnostic response times are provisional.
ESTIMATED_RESPONSE_SECONDS = MappingProxyType({
    "engine_rpm": 0.1294,
    "vehicle_speed_mph": 0.1214,
    "throttle_position_pct": 0.1102,
    "engine_load_pct": 0.0942,
    "coolant_temp_f": 0.0974,
    "intake_temp_f": 0.0942,
    "manifold_pressure_kpa": 0.0943,
    "ignition_timing_deg": 0.0959,
    "battery_voltage": 0.0158,
    "short_fuel_trim_1_pct": 0.1000,
    "long_fuel_trim_1_pct": 0.1000,
    "short_fuel_trim_2_pct": 0.1000,
    "long_fuel_trim_2_pct": 0.1000,
    "fuel_system_status": 0.1000,
    "ecu_status": 0.1000,
})

MAX_ESTIMATED_UTILIZATION = 0.85


def estimated_utilization(configs):
    """Estimate sequential request execution workload."""

    from math import isfinite

    utilization = 0.0

    for name, config in configs.items():

        if (
            not isfinite(config.poll_interval)
            or config.poll_interval <= 0
        ):
            raise ValueError(
                f"Invalid polling interval: {name}"
            )

        if (
            not isfinite(config.stale_after)
            or config.stale_after <= config.poll_interval
        ):
            raise ValueError(
                f"Invalid freshness threshold: {name}"
            )

        if name not in ESTIMATED_RESPONSE_SECONDS:
            raise ValueError(
                f"Missing response-time estimate: {name}"
            )

        utilization += (
            ESTIMATED_RESPONSE_SECONDS[name]
            / config.poll_interval
        )

    return utilization


def validate_polling_capacity(configs):
    """Reject profiles exceeding the estimated workload limit."""

    utilization = estimated_utilization(configs)

    if utilization > MAX_ESTIMATED_UTILIZATION:
        raise ValueError(
            f"Estimated polling utilization "
            f"{utilization:.1%} exceeds "
            f"{MAX_ESTIMATED_UTILIZATION:.1%}"
        )

    return utilization
