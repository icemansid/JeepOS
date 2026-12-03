import time

from rich.console import Console
from rich.live import Live

from src.obd.simulator import SimulatedVehicle
from src.display.terminal import TerminalDashboard


def main():
    console = Console()

    vehicle = SimulatedVehicle(engine_running=True)
    dashboard = TerminalDashboard()

    try:
        with Live(
            dashboard.render(vehicle.read(), source="SIMULATOR"),
            console=console,
            refresh_per_second=4,
            screen=True,
        ) as live:

            while True:
                telemetry = vehicle.read()

                live.update(
                    dashboard.render(
                        telemetry,
                        source="SIMULATOR",
                    )
                )

                time.sleep(0.25)

    except KeyboardInterrupt:
        console.print("[yellow]JeepOS stopped.[/yellow]")


if __name__ == "__main__":
    main()
