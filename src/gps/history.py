"""Snapshot the existing USB reader without opening a second serial port."""

from .telemetry import decode


def gps_readings(reader, now_ns):
    """Only publish fresh fixes. Never prevent an OBD record on GPS loss."""
    try:
        if reader is None or not reader.is_alive():
            return {}
        sample = reader.latest
        if sample is None:
            return {}
        received = round(sample[0] * 1_000_000_000)
        if not 0 <= now_ns - received < 500_000_000:
            return {}
        fix = decode(sample[1], received)
        if fix.latitude is None or fix.longitude is None:
            return {}
        stamp = fix.utc.isoformat() if fix.utc is not None else None
        values = {
            "gps_latitude": fix.latitude,
            "gps_longitude": fix.longitude,
            "gps_speed_mph": fix.speed_mph,
            "gps_altitude_ft": fix.altitude_ft,
            "gps_course_deg": fix.course_deg,
            "gps_hacc_ft": fix.hacc_ft,
            "gps_satellites": fix.satellites,
        }
        return {
            key: {"value": value, "status": "fresh", "timestamp": stamp}
            for key, value in values.items() if value is not None
        }
    except Exception:
        # An unavailable or malformed optional GPS sample must not drop OBD.
        return {}
