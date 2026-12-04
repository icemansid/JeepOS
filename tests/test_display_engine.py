"""Interactive demonstration of the JeepOS graphics engine."""

import argparse
import time
import math

from src.display.graphics import GraphicsDisplay

import pygame


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--width", type=int, default=1024)
    parser.add_argument("--height", type=int, default=768)
    parser.add_argument("--driver", default="kmsdrm")
    parser.add_argument("--duration", type=int, default=30)
    parser.add_argument("--fps", type=int, default=30)

    args = parser.parse_args()

    with GraphicsDisplay(
        width=args.width,
        height=args.height,
        driver=args.driver,
        fps=args.fps,
    ) as display:

        print("=== JeepOS Display Engine ===")

        for key, value in display.information().items():
            print(f"{key}: {value}")

        font = pygame.font.Font(None, 52)
        small = pygame.font.Font(None, 26)

        started = time.monotonic()
        frames = 0

        while display.process_events():
            elapsed = time.monotonic() - started

            if elapsed >= args.duration:
                break

            canvas = display.canvas
            canvas.fill((8, 12, 10))

            pygame.draw.rect(
                canvas,
                (70, 220, 110),
                (24, 24, 592, 432),
                3,
            )

            title = font.render(
                "JeepOS", True, (70, 220, 110)
            )

            canvas.blit(
                title,
                title.get_rect(center=(320, 70)),
            )

            center = (320, 240)

            pygame.draw.circle(
                canvas,
                (80, 90, 85),
                center,
                115,
                4,
            )

            angle = elapsed * 2

            endpoint = (
                center[0] + math.cos(angle) * 100,
                center[1] + math.sin(angle) * 100,
            )

            pygame.draw.line(
                canvas,
                (70, 220, 110),
                center,
                endpoint,
                6,
            )

            pygame.draw.circle(
                canvas,
                (70, 220, 110),
                center,
                8,
            )

            lines = [
                "GRAPHICS ENGINE ONLINE",
                f"FPS: {display.get_fps():.1f}",
                f"Elapsed: {elapsed:.1f}s",
            ]

            for i, line in enumerate(lines):
                text = small.render(
                    line, True, (230, 235, 230)
                )

                canvas.blit(
                    text,
                    text.get_rect(
                        center=(320, 375 + i * 25)
                    ),
                )

            display.present()
            display.tick()

            frames += 1

        total = time.monotonic() - started

        print(f"Frames: {frames}")
        print(f"Elapsed: {total:.2f}s")
        print(f"Average FPS: {frames / total:.2f}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nDisplay engine stopped.")
