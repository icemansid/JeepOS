"""Interactive demonstration of the JeepOS dashboard."""

import argparse
import math
import time

from datetime import datetime, timezone

from src.display.graphics import GraphicsDisplay
from src.display.dashboard import GraphicalDashboard
from src.display.theme import DAY, NIGHT, get_theme
from src.obd.telemetry import VehicleTelemetry
from src.obd.health import ConnectionState

import pygame


def simulated_telemetry(elapsed):
    throttle = 50 + 45 * math.sin(elapsed / 4)

    return VehicleTelemetry(
        timestamp=datetime.now(timezone.utc),

        vehicle_speed_mph=(
            50 + 48 * math.sin(elapsed / 6)
        ),

        engine_rpm=(
            3000 + 2700 * math.sin(elapsed / 5)
        ),

        coolant_temp_f=(
            215 + 35 * math.sin(elapsed / 8)
        ),

        battery_voltage=(
            14.2 + 1.4 * math.sin(elapsed / 7)
        ),

        engine_load_pct=(
            50 + 45 * math.sin(elapsed / 3)
        ),

        intake_temp_f=(
            80 + 15 * math.sin(elapsed / 5)
        ),

        manifold_pressure_kpa=(
            55 + 35 * math.sin(elapsed / 4)
        ),

        throttle_position_pct=throttle,

        ignition_timing_deg=(
            15 + 25 * math.sin(elapsed / 6)
        ),
    )


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--width", type=int, default=1024
    )

    parser.add_argument(
        "--height", type=int, default=768
    )

    parser.add_argument(
        "--driver", default="kmsdrm"
    )

    parser.add_argument(
        "--duration", type=int, default=60
    )

    parser.add_argument(
        "--fps", type=int, default=30
    )

    parser.add_argument(
        "--theme",
        choices=("day", "night"),
        default="night",
    )

    args = parser.parse_args()

    with GraphicsDisplay(
        width=args.width,
        height=args.height,
        driver=args.driver,
        fps=args.fps,
    ) as display:

        dashboard = GraphicalDashboard(
            theme=get_theme(args.theme)
        )

        print("=== JeepOS Complete Dashboard ===")

        for key, value in display.information().items():
            print(f"{key}: {value}")

        print("T: Toggle theme")
        print("ESC: Exit")

        started = time.monotonic()
        frames = 0
        dt = 1 / args.fps
        running = True

        while running:
            elapsed = time.monotonic() - started

            if elapsed >= args.duration:
                break

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False

                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        running = False

                    elif event.key == pygame.K_t:
                        dashboard.set_theme(
                            DAY
                            if dashboard.theme == NIGHT
                            else NIGHT
                        )

            if not running:
                break

            telemetry = simulated_telemetry(elapsed)

            dashboard.update(
                telemetry,
                dt,
                source="SIMULATOR",
                connection_state=ConnectionState.CONNECTED,
            )

            dashboard.draw(
                display.canvas,
                fps=display.get_fps(),
            )

            display.present()

            dt = display.tick()
            frames += 1

        total = time.monotonic() - started

        print(f"\nFrames: {frames}")
        print(f"Elapsed: {total:.2f}s")
        print(f"Average FPS: {frames / total:.2f}")

        print("\nFont cache statistics:")

        for key, value in dashboard.fonts.statistics().items():
            print(f"{key}: {value}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nDashboard stopped.")
