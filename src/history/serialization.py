"""Convert cached telemetry into historical observations."""

import json
import math

from datetime import timezone

from src.display.calibration import ThrottleCalibration
from src.obd.diagnostics import serialize_sensor_value
from src.obd.profiles import get_polling_profile
from src.obd.sensors import SENSORS


PAYLOAD_VERSION = 1

VALID_SOURCES = {
    "obd",
    "simulator",
    "mock",
}

ECU_AVAILABLE_STATES = {
    "connected",
    "degraded",
}


def timestamp_string(value):

    if value is None:
        return None

    if value.utcoffset() is None:
        return None

    return value.astimezone(
        timezone.utc
    ).isoformat()


def serialize_reading(
    telemetry,
    name,
    config,
    observed_at,
    source,
    connection_state,
    calibration,
):
    """Serialize one measurement without publishing stale values."""

    reading = telemetry.sensors.get(name)

    if reading is not None:

        value = reading.value
        timestamp = reading.timestamp
        supported = reading.supported

    elif source in ("simulator", "mock"):

        value = getattr(telemetry, name, None)
        timestamp = telemetry.timestamp
        supported = True

    else:

        value = None
        timestamp = None
        supported = True

    result = {
        "value": None,
        "status": "unavailable",
        "timestamp": timestamp_string(timestamp),
    }

    if not supported:

        result["status"] = "unsupported"
        return result

    if value is None or timestamp is None:
        return result

    if timestamp.utcoffset() is None:

        result["status"] = "invalid"
        return result

    age = (
        observed_at - timestamp
    ).total_seconds()

    if age < 0:

        result["status"] = "invalid"
        return result

    if age > config.stale_after:

        result["status"] = "stale"
        return result

    available = (
        connection_state in ECU_AVAILABLE_STATES
        or (
            name == "battery_voltage"
            and connection_state == "adapter_only"
        )
    )

    if not available:
        return result

    if name in SENSORS:

        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):

            result["status"] = "invalid"
            return result

    try:

        serialized = serialize_sensor_value(value)

        json.dumps(
            serialized,
            allow_nan=False,
        )

    except (TypeError, ValueError, OverflowError):

        result["status"] = "invalid"
        return result

    if name == "throttle_position_pct":

        if source == "obd":

            result["raw_value"] = serialized

        serialized = calibration.display_value(
            name,
            value,
            source.upper(),
        )

        if (
            serialized is None
            or not math.isfinite(serialized)
        ):

            result.pop("raw_value", None)
            result["status"] = "invalid"
            return result

    result["value"] = serialized
    result["status"] = "fresh"

    return result


def serialize_telemetry(
    telemetry,
    *,
    source,
    connection_state,
    observed_at,
    profile="standard",
    calibration=None,
):
    """Serialize a snapshot using the active polling profile."""

    source = source.lower()

    if source not in VALID_SOURCES:

        raise ValueError("Invalid telemetry source")

    if observed_at.utcoffset() is None:

        raise ValueError(
            "Timezone-aware observation timestamp required"
        )

    if hasattr(connection_state, "value"):

        connection_state = connection_state.value

    if calibration is None:

        calibration = ThrottleCalibration.from_environment()

    configs = get_polling_profile(profile)

    sensors = {
        name: serialize_reading(
            telemetry,
            name,
            config,
            observed_at,
            source,
            connection_state,
            calibration,
        )
        for name, config in configs.items()
    }

    return {
        "schema_version": PAYLOAD_VERSION,
        "polling_profile": profile,
        "sensors": sensors,
    }
