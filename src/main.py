"""JeepOS main application."""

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
from src.obd.profiles import (
    DEFAULT_PROFILE,
    POLLING_PROFILES,
)
from src.obd.supervisor import ConnectionSupervisor
from src.shutdown import ShutdownController
from src.logging_config import configure_logging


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
        "--polling-profile",
        choices=tuple(POLLING_PROFILES),
        default=DEFAULT_PROFILE,
        help="Sensor polling profile",
    )

    parser.add_argument(
        "--display",
        choices=["terminal", "graphics"],
        default="terminal",
        help="Dashboard display type",
    )

    parser.add_argument(
        "--theme",
        choices=["day", "night"],
        default="night",
        help="Graphical dashboard theme",
    )

    parser.add_argument(
        "--width",
        type=int,
        default=1024,
        help="Graphical output width",
    )

    parser.add_argument(
        "--height",
        type=int,
        default=768,
        help="Graphical output height",
    )

    parser.add_argument(
        "--fps",
        type=int,
        default=30,
        help="Target graphics frame rate",
    )

    parser.add_argument(
        "--dtc-scenario",
        choices=(
            "clear",
            "stored",
            "pending",
            "mixed",
            "unavailable",
        ),
        default="clear",
        help="Simulated trouble-code scenario",
    )

    parser.add_argument(
        "--driver",
        default="kmsdrm",
        help="SDL video driver",
    )

    parser.add_argument(
        "--show-fps",
        action="store_true",
        help="Show graphics frame rate",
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
        help="Telemetry snapshot interval in seconds",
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
        help="OBD-II serial device (default: JEEPOS_OBD_PORT or automatic discovery)",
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

    parser.add_argument(
        "--freeze-frame-scenario",
        choices=(
            "empty", "stored", "partial",
            "unavailable", "malformed",
        ),
        default="empty",
        help="Simulated freeze-frame scenario",
    )

    parser.add_argument(
        "--history",
        action="store_true",
        help="Enable local historical recording",
    )

    parser.add_argument(
        "--history-db",
        default=None,
        help="Override the historical database path",
    )

    parser.add_argument(
        "--history-interval",
        type=float,
        default=1.0,
        help="Historical observation interval in seconds",
    )

    parser.add_argument(
        "--gps",
        action="store_true",
        help="Capture GPS time references for shadow comparisons",
    )

    parser.add_argument(
        "--gps-history",
        action="store_true",
        help="Store and upload GPS coordinates with physical OBD history",
    )

    args = parser.parse_args()
    if args.gps_history and not (args.gps and args.history and args.source == "obd"):
        parser.error("--gps-history requires --gps --history --source obd")

    if not 0.25 <= args.history_interval <= 60:
        parser.error(
            "--history-interval must be between 0.25 and 60"
        )

    if args.history_db and not args.history:
        parser.error("--history-db requires --history")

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

    if not 1 <= args.width <= 4096:
        parser.error("--width must be between 1 and 4096")

    if not 1 <= args.height <= 4096:
        parser.error("--height must be between 1 and 4096")

    if not 1 <= args.fps <= 120:
        parser.error("--fps must be between 1 and 120")

    if not args.driver.strip():
        parser.error("--driver cannot be empty")

    return args


def create_vehicle(args):
    profile = getattr(
        args, "polling_profile", DEFAULT_PROFILE
    )

    profile_options = (
        {"polling_profile": profile}
        if profile != DEFAULT_PROFILE
        else {}
    )

    if args.source == "simulator":
        return SimulatedVehicle(
            engine_running=not args.engine_off,
            **profile_options,
        )

    if args.source == "mock":
        return MockVehicle(
            engine_running=not args.engine_off,
            failure_rate=args.failure_rate,
            **profile_options,
        )

    vehicle = OBDVehicle(
        port=args.port,
        baudrate=args.baudrate,
        protocol=args.protocol,
        timeout=args.timeout,
        **profile_options,
    )

    return ConnectionSupervisor(
        vehicle,
        reconnect_interval=args.reconnect_interval,
        shutdown_timeout=max(
            30.0,
            args.timeout * 4.0 + 15.0,
        ),
    )


def get_connection_state(vehicle):
    """Return a consistent connection state for any source."""

    if hasattr(vehicle, "state"):
        return ConnectionState(vehicle.state())

    return (
        ConnectionState.CONNECTED
        if vehicle.is_connected()
        else ConnectionState.DISCONNECTED
    )


def render_dashboard(dashboard, vehicle, source, history=None):
    """Render the existing terminal dashboard."""

    telemetry = vehicle.read()
    state = get_connection_state(vehicle)

    if history is not None:
        history.offer(telemetry, state)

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


def run_terminal(vehicle, args, console, shutdown=None, history=None, gps_reader=None):
    """Run the terminal display loop."""

    if shutdown is None:
        shutdown = ShutdownController()

    dashboard = TerminalDashboard()
    source = args.source.upper()

    def render_vehicle():
        if history is None:
            return render_dashboard(
                dashboard, vehicle, source
            )

        return render_dashboard(
            dashboard, vehicle, source, history
        )

    def render():

        panel = render_vehicle()

        if gps_reader is None:
            return panel

        from rich.console import Group
        from src.display.gps_status import gps_status

        return Group(
            panel,
            gps_status(gps_reader),
        )

    with Live(
        render(),
        console=console,
        refresh_per_second=10,
        screen=True,
    ) as live:

        while not shutdown.is_requested():
            live.update(render())

            shutdown.wait(args.interval)


def run_graphics(vehicle, args, shutdown=None, history=None):
    """Run the graphical display loop."""

    if shutdown is None:
        shutdown = ShutdownController()

    from src.display.graphics import GraphicsDisplay
    from src.display.dashboard import GraphicalDashboard
    from src.display.trouble_code_controller import (
        TroubleCodeController,
    )
    from src.display.theme import DAY, NIGHT, get_theme

    import pygame

    source = args.source.upper()
    show_fps = args.show_fps

    with GraphicsDisplay(
        width=args.width,
        height=args.height,
        fps=args.fps,
        driver=args.driver,
    ) as display:

        dashboard = GraphicalDashboard(
            theme=get_theme(args.theme)
        )

        dashboard.diagnostics_enabled = (
            getattr(
                args, "polling_profile", DEFAULT_PROFILE
            ) == "diagnostics"
        )

        logging.info(
            "Graphics initialized: %s",
            display.information(),
        )

        logging.info(
            "Graphical theme: %s",
            dashboard.theme.name,
        )

        dtc = TroubleCodeController(
            vehicle,
            source,
            scenario=getattr(args, 'dtc_scenario', 'clear'),
        )

        from src.display.freeze_frame_controller import (
            FreezeFrameController,
        )

        freeze_frame = FreezeFrameController(
            vehicle,
            args.source,
            scenario=getattr(
                args,
                "freeze_frame_scenario",
                "empty",
            ),
        )

        telemetry = None
        next_snapshot = 0.0
        dt = 1 / args.fps
        running = True

        while running and not shutdown.is_requested():

            for event in pygame.event.get():

                if event.type == pygame.QUIT:
                    running = False

                elif event.type == pygame.KEYDOWN:

                    if event.key == pygame.K_ESCAPE:
                        running = False

                    elif event.key == pygame.K_h:
                        freeze_frame.toggle()

                    elif freeze_frame.active and event.key == pygame.K_r:
                        freeze_frame.request_scan()

                    elif freeze_frame.active and event.key in (
                        pygame.K_c, pygame.K_d,
                    ):
                        freeze_frame.active = False

                    elif freeze_frame.active and event.key in (
                        pygame.K_LEFT, pygame.K_RIGHT,
                    ):
                        pass

                    elif event.key == pygame.K_c:
                        dtc.toggle()

                    elif event.key == pygame.K_r and dtc.active:
                        dtc.request_scan()

                    elif event.key == pygame.K_RIGHT and dtc.active:
                        dtc.next_page()

                    elif event.key == pygame.K_LEFT and dtc.active:
                        dtc.previous_page()

                    elif event.key == pygame.K_t:
                        dashboard.set_theme(
                            DAY
                            if dashboard.theme == NIGHT
                            else NIGHT
                        )

                        logging.info(
                            "Theme changed to %s",
                            dashboard.theme.name,
                        )

                    elif event.key == pygame.K_f:
                        show_fps = not show_fps

                    elif event.key == pygame.K_d:
                        dashboard.toggle_diagnostics()

            if not running or shutdown.is_requested():
                break

            now = time.monotonic()

            new_snapshot = (
                telemetry is None or now >= next_snapshot
            )

            if new_snapshot:
                telemetry = vehicle.read()

                next_snapshot = (
                    time.monotonic() + args.interval
                )

            state = get_connection_state(vehicle)

            if new_snapshot and history is not None:
                history.offer(telemetry, state)

            dashboard.update(
                telemetry,
                dt,
                source=source,
                connection_state=state,
            )

            dtc.update()

            if dtc.active:
                dtc.draw(
                    display.canvas,
                    dashboard.theme,
                )

            else:
                dashboard.draw(
                    display.canvas,
                    fps=(
                        display.get_fps()
                        if show_fps
                        else None
                    ),
                )

            freeze_frame.update()

            if freeze_frame.active:

                freeze_frame.draw(
                    display.canvas,
                    dashboard.theme,
                )

            display.present()

            dt = display.tick()

        logging.info("Graphical display loop stopped")


def main():
    with ShutdownController() as shutdown:
        return run_application(shutdown)


def run_application(shutdown):
    args = parse_arguments()
    console = Console()

    try:
        log_file = configure_logging(debug=args.debug)
    except (OSError, ValueError) as error:
        Console(stderr=True).print(
            f"Unable to initialize application logging: {error}",
            markup=False,
        )
        return 1


    vehicle = None
    history = None
    gps = None
    exit_code = 0

    logging.info(
        "JeepOS starting: source=%s display=%s",
        args.source,
        args.display,
    )

    try:
        if not shutdown.is_requested():
            if getattr(args, "gps", False) is True:

                try:

                    from src.gps.capture import start_worker

                    gps = start_worker()

                except Exception:

                    logging.exception(
                        "GPS startup failed"
                    )

            vehicle = create_vehicle(args)

        if shutdown.is_requested():
            pass

        elif not vehicle.connect():
            console.print(
                "[red]Unable to start data source.[/red]"
            )

            exit_code = 1

        elif shutdown.is_requested():
            pass

        else:

            if getattr(args, "history", False) is True:

                from src.history.runtime import start_history

                history = start_history(args)
                if (history is not None and gps is not None
                        and getattr(args, "gps_history", False) is True):
                    history.recorder.gps_reader = gps[2]

            options = {"shutdown": shutdown}

            if history is not None:
                options["history"] = history

            if args.display == "graphics":
                run_graphics(vehicle, args, **options)
            else:
                if gps is not None:
                    options["gps_reader"] = gps[2]
                run_terminal(
                    vehicle,
                    args,
                    console,
                    **options,
                )

    except KeyboardInterrupt:
        console.print("[yellow]JeepOS stopped.[/yellow]")

    except Exception:
        logging.exception("JeepOS application error")

        console.print(
            f"Application error. See {log_file}.",
            markup=False,
        )

        exit_code = 1

    finally:
        if gps is not None:
            gps[0].set()

        if shutdown.received_signal is not None:
            logging.info(
                "Shutdown requested by signal %s",
                shutdown.received_signal,
            )

        if vehicle is not None:
            try:
                vehicle.disconnect()

                console.print(
                    "[green]Data source disconnected.[/green]"
                )

            except Exception:
                logging.exception(
                    "Data source shutdown failed"
                )

                console.print(
                    "[red]Data source shutdown failed.[/red]"
                )

                exit_code = 1

        if history is not None:

            try:
                history.stop()
            except Exception:
                logging.exception(
                    "Historical recording shutdown failed"
                )

        if gps is not None:
            gps[1].join()

        logging.info(
            "JeepOS stopped with exit code %s",
            exit_code,
        )

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
