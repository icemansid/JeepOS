"""Read-only historical telemetry queries."""

import json
import math
import sqlite3

from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from time import monotonic
from types import MappingProxyType

from .const import SUPPORTED_SOURCES
from .mqtt_transport import history_topics


MAX_POINTS = 5000
MAX_WINDOW = timedelta(hours=24)

EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)

MEASUREMENTS = MappingProxyType({
    "engine_rpm": ("Engine RPM", "rpm"),
    "vehicle_speed_mph": ("Vehicle Speed", "mph"),
    "gps_speed_mph": ("GPS Speed", "mph"),
    "gps_altitude_ft": ("GPS Elevation MSL", "ft"),
    "gps_course_deg": ("GPS Course", "deg"),
    "gps_hacc_ft": ("GPS Horizontal Accuracy", "ft"),
    "gps_satellites": ("GPS Satellites", "sat"),
    "gps_latitude": ("GPS Latitude", "deg"),
    "gps_longitude": ("GPS Longitude", "deg"),
    "throttle_position_pct": ("Throttle Position", "%"),
    "engine_load_pct": ("Engine Load", "%"),
    "manifold_pressure_kpa": ("Manifold Pressure", "kPa"),
    "ignition_timing_deg": ("Ignition Timing", "deg"),
    "coolant_temp_f": ("Coolant Temperature", "F"),
    "intake_temp_f": ("Intake Temperature", "F"),
    "battery_voltage": ("Battery Voltage", "V"),
    "short_fuel_trim_1_pct": ("Short Fuel Trim Bank 1", "%"),
    "long_fuel_trim_1_pct": ("Long Fuel Trim Bank 1", "%"),
    "short_fuel_trim_2_pct": ("Short Fuel Trim Bank 2", "%"),
    "long_fuel_trim_2_pct": ("Long Fuel Trim Bank 2", "%"),
})

VALID_STATUSES = {
    "fresh",
    "stale",
    "unsupported",
    "unavailable",
    "invalid",
}


def parse_timestamp(value):

    if isinstance(value, str):
        value = datetime.fromisoformat(value)

    if (
        not isinstance(value, datetime)
        or value.utcoffset() is None
    ):
        raise ValueError(
            "Timezone-aware timestamp required"
        )

    return value.astimezone(timezone.utc)


def timestamp_microseconds(value):

    try:

        elapsed = parse_timestamp(value) - EPOCH

        return (
            elapsed.days * 86400000000
            + elapsed.seconds * 1000000
            + elapsed.microseconds
        )

    except (ValueError, TypeError, OverflowError):

        return None


def numeric_value(value):

    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
    ):
        return None

    try:

        if not math.isfinite(value):
            return None

    except OverflowError:

        return None

    return value


def extract_measurement(payload, name):

    result = {
        "value": None,
        "status": "unavailable",
        "timestamp": None,
    }

    if "schema_version" in payload or "sensors" in payload:

        if (
            type(payload.get("schema_version")) is not int
            or payload.get("schema_version") != 1
        ):
            result["status"] = "invalid"
            return result

        sensors = payload.get("sensors")

        if not isinstance(sensors, dict):

            result["status"] = "invalid"
            return result

        reading = sensors.get(name)

        if reading is None:
            return result

        if not isinstance(reading, dict):

            result["status"] = "invalid"
            return result

        status = reading.get("status")

        if (
            not isinstance(status, str)
            or status not in VALID_STATUSES
        ):
            result["status"] = "invalid"
            return result

        result["status"] = status

        timestamp = reading.get("timestamp")

        if isinstance(timestamp, str):
            result["timestamp"] = timestamp

        if status == "fresh":

            value = numeric_value(
                reading.get("value")
            )

            if value is None:

                result["status"] = "invalid"

            else:

                result["value"] = value

        return result

    # Compatibility with early simulated archive fixtures.
    # Do not imply that sensor freshness was verified.

    if name not in payload:
        return result

    if payload[name] is None:
        return result

    value = numeric_value(payload[name])

    if value is None:

        result["status"] = "invalid"

    else:

        result["value"] = value
        result["status"] = "legacy"

    return result


def query_archive(
    path,
    *,
    device,
    source,
    start,
    end,
    measurements=None,
    limit=MAX_POINTS,
):
    """Retrieve a bounded time window without modifying the archive."""

    history_topics(device, source)

    if source not in SUPPORTED_SOURCES:
        raise ValueError("Unsupported archive source")

    start = parse_timestamp(start)
    end = parse_timestamp(end)

    if end <= start:
        raise ValueError("Invalid time range")

    if end - start > MAX_WINDOW:
        raise ValueError("Time range exceeds 24 hours")

    if type(limit) is not int or not 1 <= limit <= MAX_POINTS:
        raise ValueError("Invalid point limit")

    if measurements is None:
        measurements = tuple(MEASUREMENTS)

    elif not isinstance(measurements, (list, tuple)):
        raise ValueError("Invalid measurement selection")

    else:
        measurements = tuple(measurements)

    if (
        not measurements
        or any(
            not isinstance(name, str)
            or name not in MEASUREMENTS
            for name in measurements
        )
        or len(set(measurements)) != len(measurements)
    ):
        raise ValueError("Invalid measurement selection")

    path = Path(path).expanduser().absolute()

    if not path.is_file():
        raise FileNotFoundError("Archive database unavailable")

    with closing(
        sqlite3.connect(
            path.as_uri() + "?mode=ro",
            uri=True,
            timeout=5,
        )
    ) as connection:

        connection.execute("PRAGMA query_only = ON")

        deadline = monotonic() + 10.0

        connection.set_progress_handler(
            lambda: monotonic() >= deadline,
            1000,
        )


        version = connection.execute(
            "PRAGMA user_version"
        ).fetchone()[0]

        if version != 1:
            raise ValueError("Unsupported archive schema")

        connection.create_function(
            "observation_microseconds",
            1,
            timestamp_microseconds,
            deterministic=True,
        )

        rows = connection.execute(
            """
            SELECT record_json
            FROM received_records
            WHERE device = ?
              AND source = ?
              AND observation_microseconds(observed_at) >= ?
              AND observation_microseconds(observed_at) < ?
            ORDER BY
                observation_microseconds(observed_at),
                record_id
            LIMIT ?
            """,
            (
                device,
                source,
                timestamp_microseconds(start),
                timestamp_microseconds(end),
                limit + 1,
            ),
        ).fetchall()

    truncated = len(rows) > limit

    points = []

    for row in rows[:limit]:

        record = json.loads(row[0])
        payload = record["payload"]

        points.append({
            "record_id": record["record_id"],
            "session_id": record["session_id"],
            "boot_id": record["boot_id"],
            "observed_at": record["observed_at"],
            "timestamp": parse_timestamp(
                record["observed_at"]
            ).isoformat(),
            "clock_quality": record["clock_quality"],
            "connection_state": record["connection_state"],
            "measurements": {
                name: extract_measurement(payload, name)
                for name in measurements
            },
        })

    return {
        "device": device,
        "source": source,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "count": len(points),
        "truncated": truncated,
        "measurements": {
            name: {
                "label": MEASUREMENTS[name][0],
                "unit": MEASUREMENTS[name][1],
            }
            for name in measurements
        },
        "points": points,
    }



def archive_info(path, *, device, source):
    """Return archive date bounds and observation count."""

    history_topics(device, source)

    if source not in SUPPORTED_SOURCES:
        raise ValueError("Unsupported archive source")

    path = Path(path).expanduser().absolute()

    if not path.is_file():
        raise FileNotFoundError("Archive database unavailable")

    with closing(
        sqlite3.connect(
            path.as_uri() + "?mode=ro",
            uri=True,
            timeout=5,
        )
    ) as connection:

        connection.execute("PRAGMA query_only = ON")

        deadline = monotonic() + 10.0

        connection.set_progress_handler(
            lambda: monotonic() >= deadline,
            1000,
        )

        version = connection.execute(
            "PRAGMA user_version"
        ).fetchone()[0]

        if version != 1:
            raise ValueError("Unsupported archive schema")

        connection.create_function(
            "observation_microseconds",
            1,
            timestamp_microseconds,
            deterministic=True,
        )

        count, first, last = connection.execute(
            """
            SELECT
                COUNT(*),
                MIN(observation_microseconds(observed_at)),
                MAX(observation_microseconds(observed_at))
            FROM received_records
            WHERE device = ? AND source = ?
            """,
            (device, source),
        ).fetchone()

    def format_timestamp(value):

        if value is None:
            return None

        return (
            EPOCH + timedelta(microseconds=value)
        ).isoformat()

    return {
        "device": device,
        "source": source,
        "count": count,
        "first_observation": format_timestamp(first),
        "last_observation": format_timestamp(last),
    }
