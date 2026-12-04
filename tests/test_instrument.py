"""Interactive JeepOS digital instrument demonstration."""

import argparse
import math
import time

from src.display.graphics import GraphicsDisplay
from src.display.fonts import FontManager
from src.display.instrument import (
    DigitalInstrument,
    InstrumentConfig,
)
from src.display.theme import get_theme
from src.obd.telemetry import SensorStatus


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

        configs = [
            InstrumentConfig(
                "COOLANT", "°F",
                maximum=260,
                warning_high=215,
                critical_high=240,
            ),
            InstrumentConfig(
                "BATTERY", "V",
                minimum=0,
                maximum=16,
                decimals=1,
                warning_low=12,
                critical_low=11,
                warning_high=15,
                critical_high=15.5,
            ),
            InstrumentConfig(
                "ENGINE LOAD", "%",
            ),
            InstrumentConfig(
                "INTAKE", "°F",
                minimum=-40,
                maximum=160,
            ),
            InstrumentConfig(
                "MANIFOLD", "kPa",
                maximum=110,
            ),
            InstrumentConfig(
                "THROTTLE", "%",
            ),
            InstrumentConfig(
                "IGNITION TIMING", "°",
                minimum=-30,
                maximum=60,
                show_bar=False,
                signed_timing=True,
            ),
        ]

        instruments = []

        for index, config in enumerate(configs):
            if index < 6:
                column = index % 3
                row = index // 3

                rect = (
                    30 + column * 196,
                    100 + row * 100,
                    188,
                    90,
                )
            else:
                rect = (30, 300, 580, 90)

            instruments.append(
                DigitalInstrument(
                    config=config,
                    rect=rect,
                    fonts=fonts,
                    theme=theme,
                )
            )

        print("=== JeepOS Digital Instrument Test ===")

        for key, value in display.information().items():
            print(f"{key}: {value}")

        started = time.monotonic()
        frames = 0

        while display.process_events():
            elapsed = time.monotonic() - started

            if elapsed >= args.duration:
                break

            values = [
                200 + 50 * math.sin(elapsed / 4),
                13.5 + 2 * math.sin(elapsed / 3),
                50 + 40 * math.sin(elapsed / 2),
                75 + 15 * math.sin(elapsed / 5),
                50 + 30 * math.sin(elapsed / 3),
                50 + 40 * math.sin(elapsed / 4),
                10 + 20 * math.sin(elapsed / 3),
            ]

            for instrument, value in zip(
                instruments, values
            ):
                instrument.set_value(value)

            # Exercise sensor availability states.
            phase = int(elapsed) % 12

            if 4 <= phase < 6:
                instruments[3].set_value(
                    values[3],
                    SensorStatus.STALE,
                )

            elif 6 <= phase < 8:
                instruments[3].set_value(
                    None,
                    SensorStatus.UNAVAILABLE,
                )

            elif 8 <= phase < 10:
                instruments[3].set_value(
                    None,
                    SensorStatus.UNSUPPORTED,
                )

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
                "DIGITAL INSTRUMENT TEST",
                (610, 35),
                18,
                theme.muted,
                align="topright",
            )

            for instrument in instruments:
                instrument.draw(canvas)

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
            display.tick()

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
        print("\nInstrument demonstration stopped.")
