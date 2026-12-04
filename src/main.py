import argparse
import time

from rich.console import Console
from rich.live import Live

from src.obd.simulator import SimulatedVehicle
from src.display.terminal import TerminalDashboard


def parse_arguments():
    parser = argparse.ArgumentParser(
        prog="JeepOS",
        description="2004 Jeep Wrangler telemetry display",
    )

    parser.add_argument(
        "--source",
        choices=["simulator"],
        default="simulator",
        help="Vehicle telemetry data source",
    )

    parser.add_argument(
        "--display",
        choices=["terminal"],
        default="terminal",
        help="Dashboard display type",
    )

    parser.add_argument(
        "--engine-off",
        action="store_true",
        help="Simulate the engine being off",
    )

    parser.add_argument(
        "--interval",
        type=float,
        default=0.25,
        help="Telemetry refresh interval in seconds",
    )

    args = parser.parse_args()

    if not 0.1 <= args.interval <= 60:
        parser.error("--interval must be between 0.1 and 60 seconds")

    return args


def main():
    args = parse_arguments()
    console = Console()

    vehicle = SimulatedVehicle(
        engine_running=not args.engine_off
    )

    dashboard = TerminalDashboard()
    source = args.source.upper()

    try:
        if not vehicle.connect():
            console.print("[red]Unable to connect to data source.[/red]")
            return 1

        with Live(
            dashboard.render(vehicle.read(), source=source),
            console=console,
            refresh_per_second=4,
            screen=True,
        ) as live:

            while True:
                telemetry = vehicle.read()

                live.update(
                    dashboard.render(
                        telemetry,
                        source=source,
                    )
                )

                time.sleep(args.interval)

    except KeyboardInterrupt:
        console.print("[yellow]JeepOS stopped.[/yellow]")

    finally:
        vehicle.disconnect()
        console.print("[green]Data source disconnected.[/green]")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
