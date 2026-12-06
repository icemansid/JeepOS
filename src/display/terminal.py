from rich.align import Align
from rich.console import Group
from rich.panel import Panel
from rich.progress_bar import ProgressBar
from rich.table import Table
from rich.text import Text

from src.display.calibration import ThrottleCalibration
from src.obd.health import ConnectionState
from src.obd.sensors import SENSORS
from src.display.diagnostic_view import (
    diagnostic_rows,
    has_diagnostics,
)
from src.obd.telemetry import VehicleTelemetry


class TerminalDashboard:
    """Connection-aware vehicle telemetry dashboard."""

    INSTRUMENTS = [
        ("engine_rpm", "Engine Speed", "RPM", 6000, 0),
        ("vehicle_speed_mph", "Vehicle Speed", "MPH", 100, 1),
        ("coolant_temp_f", "Coolant Temperature", "°F", 260, 1),
        ("intake_temp_f", "Intake Temperature", "°F", 150, 1),
        ("throttle_position_pct", "Throttle Position", "%", 100, 1),
        ("engine_load_pct", "Engine Load", "%", 100, 1),
        ("battery_voltage", "Battery Voltage", "V", 16, 2),
        ("manifold_pressure_kpa", "Manifold Pressure", "kPa", 110, 1),
        ("ignition_timing_deg", "Ignition Timing", "°", 60, 1),
    ]

    STATUS_COLORS = {
        "fresh": "green",
        "stale": "yellow",
        "unavailable": "red",
        "unsupported": "dim",
    }

    CONNECTION_COLORS = {
        "connected": "green",
        "connecting": "cyan",
        "adapter_only": "cyan",
        "degraded": "yellow",
        "reconnecting": "yellow",
        "disconnected": "red",
    }

    def __init__(self):
        self.throttle_calibration = (
            ThrottleCalibration.from_environment()
        )

    @staticmethod
    def format_value(value, unit="", decimals=1):
        if value is None:
            return "--"

        return f"{value:,.{decimals}f} {unit}".strip()

    def render_diagnostics(self, telemetry, source, state):

        summary, monitors = diagnostic_rows(
            telemetry, state
        )

        def make_table(title, rows):

            table = Table(
                title=title,
                expand=True,
                show_header=False,
                box=None,
            )

            table.add_column(ratio=2)
            table.add_column(
                justify="right",
                ratio=2,
            )

            for row in rows:

                color = self.STATUS_COLORS.get(
                    row.status, "white"
                )

                if row.status == "fresh":
                    if row.severity == "danger":
                        color = "red"
                    elif row.severity == "warning":
                        color = "yellow"
                    else:
                        color = "white"

                table.add_row(
                    row.label,
                    Text(row.display_text, style=color),
                )

            return table

        content = Table.grid(expand=True)

        content.add_column(ratio=1)
        content.add_column(ratio=1)

        content.add_row(
            make_table("ENGINE DIAGNOSTICS", summary),
            make_table("EMISSIONS READINESS", monitors),
        )

        header = Text(
            f"{source} | "
            f"{state.value.upper().replace('_', ' ')}"
        )

        return Panel(
            Group(
                Align.center(header),
                Text(""),
                content,
                Text(""),
                Align.center(
                    Text("Read-only diagnostic profile")
                ),
            ),
            title="JeepOS Diagnostics",
            subtitle="Ctrl+C to exit",
            border_style=self.CONNECTION_COLORS.get(
                state.value, "white"
            ),
        )

    def render(
        self,
        telemetry: VehicleTelemetry,
        source: str = "UNKNOWN",
        connection_state: ConnectionState = ConnectionState.CONNECTED,
        statistics: dict | None = None,
    ) -> Panel:

        statistics = statistics or {}

        if has_diagnostics(telemetry):
            return self.render_diagnostics(
                telemetry,
                source,
                connection_state,
            )

        table = Table(expand=True, show_header=True)

        table.add_column("Instrument", style="cyan", ratio=3)
        table.add_column("Reading", justify="right", ratio=2)
        table.add_column("Indicator", ratio=3)
        table.add_column("Age", justify="right")
        table.add_column("Status")

        for name, label, unit, maximum, decimals in self.INSTRUMENTS:

            sensor = telemetry.sensors.get(name)

            if sensor is not None:
                value = sensor.value
                age = sensor.age_seconds()

                status = sensor.status(
                    SENSORS[name].stale_after
                ).value

            else:
                value = getattr(telemetry, name)
                age = telemetry.age_seconds() if value is not None else None

                if value is None:
                    status = "unavailable"
                elif telemetry.is_stale():
                    status = "stale"
                else:
                    status = "fresh"

            if (
                connection_state not in (
                    ConnectionState.CONNECTED,
                    ConnectionState.DEGRADED,
                )
                and status == "fresh"
                and not (
                    name == "battery_voltage"
                    and connection_state
                    == ConnectionState.ADAPTER_ONLY
                )
            ):
                status = "stale"

            value = self.throttle_calibration.display_value(
                name, value, source
            )

            color = self.STATUS_COLORS.get(status, "white")

            reading = Text(
                self.format_value(value, unit, decimals),
                style=color,
            )

            if value is None:
                indicator = Text("NO DATA", style="dim")

            elif status != "fresh":
                indicator = Text(status.upper(), style=color)

            elif name == "ignition_timing_deg":
                indicator = Text(
                    "BTDC" if value > 0 else
                    "ATDC" if value < 0 else "TDC",
                    style=color,
                )

            else:
                indicator = ProgressBar(
                    total=maximum,
                    completed=max(0, min(value, maximum)),
                    complete_style=color,
                )

            table.add_row(
                label,
                reading,
                indicator,
                f"{age:.2f}s" if age is not None else "--",
                Text(status.upper(), style=color),
            )

        state = connection_state.value
        state_label = state.upper().replace("_", " ")
        connection_color = self.CONNECTION_COLORS.get(state, "white")

        header = Text.from_markup(
            f"Source: {source} | "
            f"[{connection_color}]{state_label}[/{connection_color}]"
        )

        stats = statistics.get("telemetry", statistics)

        total = stats.get("total_requests", 0)
        failed = stats.get("failed_requests", 0)
        rate = stats.get("success_rate")

        if total and rate is not None:
            footer = Text(
                f"Requests: {total:,} | "
                f"Success: {rate:.1f}% | "
                f"Failed: {failed:,}"
            )

        elif source == "SIMULATOR":
            footer = Text("Direct simulated telemetry")

        else:
            footer = Text("Waiting for sensor data...")

        if "connection_attempts" in statistics:
            footer.append(
                f" | ECU connections: "
                f"{statistics['successful_connections']}"
                f"/{statistics['connection_attempts']}"
            )

        return Panel(
            Group(
                Align.center(
                    Text("2004 Jeep Wrangler", style="bold white")
                ),
                Align.center(header),
                Text(""),
                table,
                Text(""),
                Align.center(footer),
            ),
            title="[bold green]JeepOS[/bold green]",
            subtitle="Ctrl+C to exit",
            border_style=connection_color,
        )
