"""Shared connection-aware diagnostic presentation."""

from dataclasses import dataclass

from src.obd.diagnostics import ECUStatus, FuelSystemStatus
from src.obd.health import ConnectionState
from src.obd.profiles import get_polling_profile
from src.obd.sensors import SENSORS


DIAGNOSTIC_CONFIGS = {
    name: config
    for name, config in get_polling_profile("diagnostics").items()
    if name not in SENSORS
}

TRIM_LABELS = {
    "short_fuel_trim_1_pct": "STFT Bank 1",
    "long_fuel_trim_1_pct": "LTFT Bank 1",
    "short_fuel_trim_2_pct": "STFT Bank 2",
    "long_fuel_trim_2_pct": "LTFT Bank 2",
}

MONITOR_LABELS = {
    "MISFIRE_MONITORING": "Misfire",
    "FUEL_SYSTEM_MONITORING": "Fuel system",
    "COMPONENT_MONITORING": "Components",
    "CATALYST_MONITORING": "Catalyst",
    "HEATED_CATALYST_MONITORING": "Heated catalyst",
    "EVAPORATIVE_SYSTEM_MONITORING": "Evaporative system",
    "SECONDARY_AIR_SYSTEM_MONITORING": "Secondary air",
    "OXYGEN_SENSOR_MONITORING": "Oxygen sensor",
    "OXYGEN_SENSOR_HEATER_MONITORING": "O2 sensor heater",
    "EGR_VVT_SYSTEM_MONITORING": "EGR / VVT",
    "NMHC_CATALYST_MONITORING": "NMHC catalyst",
    "NOX_SCR_AFTERTREATMENT_MONITORING": "NOx / SCR",
    "BOOST_PRESSURE_MONITORING": "Boost pressure",
    "EXHAUST_GAS_SENSOR_MONITORING": "Exhaust gas sensor",
    "PM_FILTER_MONITORING": "Particulate filter",
}


@dataclass(frozen=True)
class DiagnosticRow:
    label: str
    value: str
    status: str = "fresh"
    severity: str = "normal"

    @property
    def display_text(self):
        if self.status != "fresh":
            return self.status.upper()

        return self.value


def has_diagnostics(telemetry):
    return telemetry is not None and any(
        name in telemetry.sensors
        for name in DIAGNOSTIC_CONFIGS
    )


def diagnostic_reading(telemetry, name, state):

    if telemetry is None:
        return None, "unavailable"

    sensor = telemetry.sensors.get(name)

    if sensor is None:
        return None, "unavailable"

    status = sensor.status(
        DIAGNOSTIC_CONFIGS[name].stale_after
    ).value

    if (
        status == "fresh"
        and state not in (
            ConnectionState.CONNECTED,
            ConnectionState.DEGRADED,
        )
    ):
        status = "stale"

    if status != "fresh":
        return None, status

    return sensor.value, status


def compact_fuel_status(value):

    if value is None:
        return "--"

    text = value.lower()

    if text.startswith("closed loop"):
        return (
            "Closed (fault)"
            if "fault" in text
            else "Closed loop"
        )

    if text.startswith("open loop"):

        if "temperature" in text:
            return "Open (warmup)"

        if "failure" in text:
            return "Open (failure)"

        if "load" in text or "deceleration" in text:
            return "Open (load/cut)"

        return "Open loop"

    return "Unknown"


def diagnostic_rows(
    telemetry,
    state=ConnectionState.CONNECTED,
):
    """Return presentation rows without displaying stale values."""

    summary = []
    monitors = []

    for name, label in TRIM_LABELS.items():

        value, status = diagnostic_reading(
            telemetry, name, state
        )

        summary.append(
            DiagnosticRow(
                label,
                f"{value:+.1f}%" if value is not None else "--",
                status,
            )
        )

    fuel, fuel_status = diagnostic_reading(
        telemetry,
        "fuel_system_status",
        state,
    )

    for number in (1, 2):

        value = (
            getattr(fuel, f"system_{number}")
            if isinstance(fuel, FuelSystemStatus)
            else None
        )

        status = fuel_status

        if status == "fresh" and value is None:
            status = "unavailable"

        text = compact_fuel_status(value)

        severity = (
            "warning"
            if "fault" in text or "failure" in text
            else "normal"
        )

        summary.append(
            DiagnosticRow(
                f"Fuel system {number}",
                text,
                status,
                severity,
            )
        )

    ecu, ecu_status = diagnostic_reading(
        telemetry, "ecu_status", state
    )

    if isinstance(ecu, ECUStatus):

        summary.extend([
            DiagnosticRow(
                "Check-engine light",
                "ON" if ecu.mil else "OFF",
                severity="danger" if ecu.mil else "normal",
            ),
            DiagnosticRow(
                "Reported DTC count",
                str(ecu.dtc_count),
                severity="warning" if ecu.dtc_count else "normal",
            ),
            DiagnosticRow(
                "Readiness",
                (
                    f"{ecu.completed_monitors}/"
                    f"{ecu.supported_monitors} complete"
                    if ecu.supported_monitors
                    else "None reported"
                ),
                severity=(
                    "warning"
                    if ecu.incomplete_monitors
                    else "normal"
                ),
            ),
        ])

        for monitor in ecu.monitors:

            label = MONITOR_LABELS.get(
                monitor.name,
                monitor.name.replace(
                    "_MONITORING", ""
                ).replace("_", " ").title(),
            )

            monitors.append(
                DiagnosticRow(
                    label,
                    "Complete" if monitor.complete else "Incomplete",
                    status=(
                        "fresh" if monitor.available
                        else "unsupported"
                    ),
                    severity=(
                        "warning"
                        if monitor.available and not monitor.complete
                        else "normal"
                    ),
                )
            )

    else:

        summary.extend(
            DiagnosticRow(label, "--", ecu_status)
            for label in (
                "Check-engine light",
                "Reported DTC count",
                "Readiness",
            )
        )

        monitors.append(
            DiagnosticRow(
                "Monitor information",
                "--",
                ecu_status,
            )
        )

    return tuple(summary), tuple(monitors)
