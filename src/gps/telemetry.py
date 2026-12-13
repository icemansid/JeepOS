"""JeepOS structured GPS telemetry."""

import struct
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone


@dataclass(frozen=True, slots=True)
class GPSFix:
    received_ns: int
    tow_ms: int
    utc: datetime | None
    fix_type: int
    satellites: int
    latitude: float | None = field(repr=False)
    longitude: float | None = field(repr=False)
    altitude_ft: float | None
    hacc_ft: float | None
    speed_mph: float | None
    course_deg: float | None


def decode(p, received_ns):
    """Decode an 84-byte u-blox 7 NAV-PVT message."""

    if len(p) != 84:
        raise ValueError("Expected 84-byte NAV-PVT")

    tow, y, m, d, hh, mm, ss, valid, _, nano = (
        struct.unpack_from("<IH6BIi", p)
    )

    utc = None

    if valid & 7 == 7 and -10**9 <= nano <= 10**9:

        try:
            utc = datetime(
                y, m, d, hh, mm, ss,
                tzinfo=timezone.utc,
            )

            utc += timedelta(
                microseconds=nano // 1000
            )

        except (ValueError, OverflowError):
            utc = None

    kind, flags, _, sats = p[20:24]

    lon, lat, _, alt, acc = struct.unpack_from(
        "<4iI", p, 24
    )

    speed, heading, sacc, headacc = struct.unpack_from(
        "<iiII", p, 60
    )

    good = (
        kind in (2, 3)
        and flags & 1
        and abs(lat) <= 900000000
        and abs(lon) <= 1800000000
    )

    course = None

    if (
        good
        and speed >= max(894, 2 * sacc)
        and headacc <= 3000000
    ):
        course = (heading / 100000) % 360

    return GPSFix(
        received_ns,
        tow,
        utc,
        kind,
        sats,
        lat / 1e7 if good else None,
        lon / 1e7 if good else None,
        alt / 304.8 if good and kind == 3 else None,
        acc / 304.8 if good else None,
        speed / 447.04 if good and speed >= 0 else None,
        course,
    )
