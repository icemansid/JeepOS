"""Structured, read-only OBD-II diagnostic measurements."""

from dataclasses import dataclass, asdict
from math import isfinite

from obd.OBDResponse import Status, StatusTest


@dataclass(frozen=True)
class FuelSystemStatus:
    """Fuel control status for up to two systems."""

    system_1: str | None
    system_2: str | None


@dataclass(frozen=True)
class ReadinessMonitor:
    """Individual emissions monitor state."""

    name: str
    available: bool
    complete: bool | None


@dataclass(frozen=True)
class ECUStatus:
    """MIL, reported DTC count and emissions readiness."""

    mil: bool
    dtc_count: int
    ignition_type: str
    monitors: tuple[ReadinessMonitor, ...]

    @property
    def supported_monitors(self):
        return sum(
            monitor.available
            for monitor in self.monitors
        )

    @property
    def completed_monitors(self):
        return sum(
            monitor.available and monitor.complete is True
            for monitor in self.monitors
        )

    @property
    def incomplete_monitors(self):
        return tuple(
            monitor.name
            for monitor in self.monitors
            if monitor.available
            and monitor.complete is False
        )


SensorValue = float | FuelSystemStatus | ECUStatus


def decode_fuel_status(value):
    """Normalize the library's two fuel system strings."""

    if not isinstance(value, tuple) or len(value) != 2:
        return None

    if not all(isinstance(item, str) for item in value):
        return None

    first, second = (
        item.strip() or None
        for item in value
    )

    if first is None and second is None:
        return None

    return FuelSystemStatus(first, second)


def decode_ecu_status(value):
    """Normalize the library status response."""

    if not isinstance(value, Status):
        return None

    mil = value.MIL
    count = value.DTC_count
    ignition = value.ignition_type

    if type(mil) is not bool:
        return None

    if type(count) is not int or not 0 <= count <= 127:
        return None

    if ignition not in {"spark", "compression"}:
        return None

    monitors = []

    for name, monitor in vars(value).items():

        if not isinstance(name, str):
            continue

        if not isinstance(name, str):
            continue

        if not name.endswith("_MONITORING"):
            continue

        if not isinstance(monitor, StatusTest):
            continue

        available = monitor.available
        complete = monitor.complete

        if type(available) is not bool:
            return None

        if available and type(complete) is not bool:
            return None

        monitors.append(
            ReadinessMonitor(
                name=name,
                available=available,
                complete=complete if available else None,
            )
        )

    if not monitors:
        return None

    return ECUStatus(
        mil=mil,
        dtc_count=count,
        ignition_type=ignition,
        monitors=tuple(
            sorted(monitors, key=lambda item: item.name)
        ),
    )


def decode_diagnostic_value(kind, value):

    if kind == "fuel_status":
        return decode_fuel_status(value)

    if kind == "ecu_status":
        return decode_ecu_status(value)

    raise ValueError(
        f"Unknown diagnostic value kind: {kind}"
    )


def valid_sensor_value(kind, value):
    """Validate values according to sensor configuration."""

    if kind == "fuel_status":
        return isinstance(value, FuelSystemStatus)

    if kind == "ecu_status":
        return isinstance(value, ECUStatus)

    if kind != "numeric":
        return False

    if value is None or isinstance(value, bool):
        return False

    try:
        return isfinite(value)
    except (TypeError, ValueError, OverflowError):
        return False


def serialize_sensor_value(value):
    """Return a JSON-compatible sensor value."""

    if isinstance(value, (FuelSystemStatus, ECUStatus)):
        return asdict(value)

    return value
