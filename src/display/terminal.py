from rich.align import Align
from rich.console import Group
from rich.panel import Panel
from rich.progress_bar import ProgressBar
from rich.table import Table
from rich.text import Text

from src.obd.telemetry import VehicleTelemetry


class TerminalDashboard:
    """Renders vehicle telemetry as a terminal dashboard."""

    @staticmethod
    def format_value(value, unit="", decimals=1):
        if value is None:
            return "--"
        return f"{value:,.{decimals}f} {unit}".strip()

    def render(
        self,
        telemetry: VehicleTelemetry,
        source: str = "UNKNOWN",
    ) -> Panel:

        table = Table(expand=True, show_header=True)

        table.add_column("Instrument", style="cyan", ratio=2)
        table.add_column("Reading", justify="right", ratio=1)
        table.add_column("Indicator", ratio=3)

        def add_reading(label, value, unit, maximum, decimals=1):
            reading = self.format_value(value, unit, decimals)

            if value is None:
                indicator = Text("NO DATA", style="dim")
            else:
                indicator = ProgressBar(
                    total=maximum,
                    completed=max(0, min(value, maximum)),
                    complete_style="green",
                )

            table.add_row(label, reading, indicator)

        add_reading(
            "Engine Speed",
            telemetry.engine_rpm,
            "RPM", 6000, 0,
        )

        add_reading(
            "Vehicle Speed",
            telemetry.vehicle_speed_mph,
            "MPH", 100,
        )

        add_reading(
            "Coolant Temperature",
            telemetry.coolant_temp_f,
            "°F", 260,
        )

        add_reading(
            "Intake Temperature",
            telemetry.intake_temp_f,
            "°F", 150,
        )

        add_reading(
            "Throttle Position",
            telemetry.throttle_position_pct,
            "%", 100,
        )

        add_reading(
            "Engine Load",
            telemetry.engine_load_pct,
            "%", 100,
        )

        add_reading(
            "Battery Voltage",
            telemetry.battery_voltage,
            "V", 16, 2,
        )

        status = (
            "[red]STALE DATA[/red]"
            if telemetry.is_stale()
            else "[green]DATA ACTIVE[/green]"
        )

        footer = Text.from_markup(
            f"Source: {source} | {status} | "
            f"Data age: {telemetry.age_seconds():.2f}s"
        )

        return Panel(
            Group(
                Align.center(
                    Text(
                        "2004 Jeep Wrangler",
                        style="bold white",
                    )
                ),
                Text(""),
                table,
                Text(""),
                Align.center(footer),
            ),
            title="[bold green]JeepOS[/bold green]",
            subtitle="Ctrl+C to exit",
            border_style="green",
        )
