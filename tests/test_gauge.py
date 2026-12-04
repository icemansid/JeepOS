"""Interactive JeepOS analog gauge demonstration."""

import argparse
import math
import time

from src.display.graphics import GraphicsDisplay
from src.display.fonts import FontManager
from src.display.gauge import AnalogGauge, GaugeConfig
from src.display.theme import get_theme

import pygame


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--driver", default="kmsdrm")
    parser.add_argument("--width", type=int, default=1024)
    parser.add_argument("--height", type=int, default=768)
    parser.add_argument("--duration", type=float, default=30)
    parser.add_argument(
        "--theme",
        choices=["day", "night"],
        default="night",
    )

    args = parser.parse_args()
    theme = get_theme(args.theme)

    with GraphicsDisplay(
        width=args.width,
        height=args.height,
        driver=args.driver,
        fps=30,
    ) as display:

        fonts = FontManager()

        speedometer = AnalogGauge(
            config=GaugeConfig(
                label="VEHICLE SPEED",
                unit="MPH",
                maximum=100,
                major_intervals=10,
                minor_intervals=5,
            ),
            center=(170, 225),
            radius=125,
            fonts=fonts,
            theme=theme,
        )

        tachometer = AnalogGauge(
            config=GaugeConfig(
                label="ENGINE SPEED",
                unit="RPM",
                maximum=6000,
                major_intervals=6,
                minor_intervals=5,
                label_divisor=1000,
            ),
            center=(470, 225),
            radius=125,
            fonts=fonts,
            theme=theme,
        )

        print("=== JeepOS Analog Gauge Test ===")

        for key, value in display.information().items():
            print(f"{key}: {value}")

        started = time.monotonic()
        frames = 0
        dt = 1 / 30

        while display.process_events():
            elapsed = time.monotonic() - started

            if elapsed >= args.duration:
                break

            speed = 50 + 50 * math.sin(elapsed / 3)
            rpm = 750 + 5000 * (
                0.5 + 0.5 * math.sin(elapsed / 2)
            )

            speedometer.set_value(speed)
            tachometer.set_value(rpm)

            speedometer.update(dt)
            tachometer.update(dt)

            canvas = display.canvas
            canvas.fill(theme.background)

            fonts.draw(
                canvas,
                "JeepOS",
                (30, 30),
                32,
                theme.primary,
                bold=True,
            )

            fonts.draw(
                canvas,
                "SIMULATED TELEMETRY",
                (610, 35),
                18,
                theme.muted,
                align="topright",
            )

            pygame.draw.line(
                canvas,
                theme.border,
                (30, 65),
                (610, 65),
                2,
            )

            speedometer.draw(canvas)
            tachometer.draw(canvas)

            fonts.draw(
                canvas,
                f"FPS: {display.get_fps():.1f}",
                (30, 440),
                18,
                theme.muted,
            )

            fonts.draw(
                canvas,
                f"THEME: {theme.name.upper()}",
                (610, 440),
                18,
                theme.muted,
                align="topright",
            )

            display.present()

            dt = display.tick()
            frames += 1

        total = time.monotonic() - started

        print(f"\nFrames: {frames}")
        print(f"Elapsed: {total:.2f}s")
        print(f"Average FPS: {frames / total:.2f}")

        print("\nFont cache statistics:")

        for key, value in fonts.statistics().items():
            print(f"{key}: {value}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nGauge demonstration stopped.")
