"""JeepOS terminal GPS status display."""

from time import monotonic
from zoneinfo import ZoneInfo

from rich.text import Text

from src.gps.telemetry import decode


CENTRAL = ZoneInfo("America/Chicago")


def gps_status(reader):
    """Render the most recent GPS observation."""

    if not reader.is_alive():

        return Text(
            "GPS | Reader stopped",
            style="red",
        )

    sample = reader.latest

    if (
        sample is None
        or not 0 <= monotonic() - sample[0] < 0.5
    ):

        return Text(
            "GPS | Waiting for fresh data",
            style="yellow",
        )

    fix = decode(
        sample[1],
        round(sample[0] * 1e9),
    )

    clock = (
        fix.utc.astimezone(CENTRAL).strftime(
            "%I:%M:%S %p %Z"
        )
        if fix.utc
        else "Time unresolved"
    )

    valid = fix.latitude is not None

    state = (
        f"{fix.fix_type}D"
        if valid
        else "No fix"
    )

    line = Text(
        f"GPS | {state} | "
        f"{fix.satellites} sats | "
        f"{clock}",
        style="green" if valid else "yellow",
    )

    if valid:

        def fmt(value, spec, unit):

            if value is None:
                return "--"

            return f"{value:{spec}}{unit}"

        line.append(
            f"\nSpeed {fmt(fix.speed_mph, '.1f', ' mph')} | "
            f"MSL {fmt(fix.altitude_ft, ',.0f', ' ft')} | "
            f"hAcc {fmt(fix.hacc_ft, '.1f', ' ft')} | "
            f"Course {fmt(fix.course_deg, '.1f', '°')}",
            style="cyan",
        )

    return line
