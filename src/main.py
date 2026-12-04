import argparse
import logging
import time

from rich.console import Console
from rich.live import Live

from src.display.terminal import TerminalDashboard
from src.obd.health import ConnectionState
from src.obd.simulator import SimulatedVehicle
from src.obd.mock_vehicle import MockVehicle
from src.obd.vehicle import OBDVehicle, DEFAULT_PORT
from src.obd.supervisor import ConnectionSupervisor


def parse_arguments():
    parser = argparse.ArgumentParser(
        prog="JeepOS",
        description="2004 Jeep Wrangler telemetry display",
    )

    parser.add_argument(
        "--source",
        choices=["simulator", "mock", "obd"],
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
        help="Simulate ignition on, engine off",
    )

    parser.add_argument(
        "--interval",
        type=float,
        default=0.25,
        help="Dashboard refresh interval in seconds",
    )

    parser.add_argument(
        "--failure-rate",
        type=float,
        default=0.05,
        help="Mock communication failure probability",
    )

    parser.add_argument(
        "--port",
        default=DEFAULT_PORT,
        help="OBD-II serial device",
    )

    parser.add_argument(
        "--baudrate",
        type=int,
        default=115200,
        help="OBD-II serial baud rate",
    )

    parser.add_argument(
        "--protocol",
        default="2",
        help="OBD-II protocol ID",
    )

    parser.add_argument(
        "--timeout",
        type=float,
        default=2.0,
        help="OBD-II communication timeout",
    )

    parser.add_argument(
        "--reconnect-interval",
        type=float,
        default=5.0,
        help="Delay between connection attempts",
    )

    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable debug logging",
    )

    args = parser.parse_args()

    if not 0.1 <= args.interval <= 60:
        parser.error("--interval must be between 0.1 and 60")

    if not 0 <= args.failure_rate <= 1:
        parser.error("--failure-rate must be between 0 and 1")

    if not 0 < args.timeout <= 60:
        parser.error("--timeout must be between 0 and 60")

    if not 0 < args.reconnect_interval <= 300:
        parser.error("--reconnect-interval must be between 0 and 300")

    if args.baudrate <= 0:
        parser.error("--baudrate must be positive")

    if args.source == "obd" and args.engine_off:
        parser.error("--engine-off is only for simulated sources")

    return args


def create_vehicle(args):
    if args.source == "simulator":
        return SimulatedVehicle(
            engine_running=not args.engine_off,
        )

    if args.source == "mock":
        return MockVehicle(
            engine_running=not args.engine_off,
            failure_rate=args.failure_rate,
        )

    vehicle = OBDVehicle(
        port=args.port,
        baudrate=args.baudrate,
        protocol=args.protocol,
        timeout=args.timeout,
    )

    return ConnectionSupervisor(
        vehicle,
        reconnect_interval=args.reconnect_interval,
    )


def render_dashboard(dashboard, vehicle, source):
    telemetry = vehicle.read()

    if hasattr(vehicle, "state"):
        state = vehicle.state()
    else:
        state = (
            ConnectionState.CONNECTED
            if vehicle.is_connected()
            else ConnectionState.DISCONNECTED
        )

    statistics = (
        vehicle.statistics()
        if hasattr(vehicle, "statistics")
        else {}
    )

    return dashboard.render(
        telemetry,
        source=source,
        connection_state=state,
        statistics=statistics,
    )


def main():
    args = parse_arguments()
    console = Console()

    logging.basicConfig(
        filename="jeepos.log",
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    vehicle = create_vehicle(args)
    dashboard = TerminalDashboard()
    source = args.source.upper()

    exit_code = 0

    try:
        if not vehicle.connect():
            console.print("[red]Unable to start data source.[/red]")
            return 1

        with Live(
            render_dashboard(dashboard, vehicle, source),
            console=console,
            refresh_per_second=10,
            screen=True,
        ) as live:

            while True:
                live.update(
                    render_dashboard(
                        dashboard,
                        vehicle,
                        source,
                    )
                )

                time.sleep(args.interval)

    except KeyboardInterrupt:
        console.print("[yellow]JeepOS stopped.[/yellow]")

    except Exception:
        logging.exception("JeepOS application error")
        console.print("[red]Application error. See jeepos.log.[/red]")
        exit_code = 1

    finally:
        try:
            vehicle.disconnect()
            console.print("[green]Data source disconnected.[/green]")

        except Exception:
            logging.exception("Data source shutdown failed")
            console.print("[red]Data source shutdown failed.[/red]")
            exit_code = 1

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
