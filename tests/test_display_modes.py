import os
import argparse
import time
import math

os.environ["SDL_VIDEODRIVER"] = "kmsdrm"
os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"

import pygame


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--duration", type=int, default=30)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--static", action="store_true")

    args = parser.parse_args()

    pygame.display.init()
    pygame.font.init()

    try:
        screen = pygame.display.set_mode(
            (args.width, args.height),
            pygame.FULLSCREEN,
        )

        pygame.mouse.set_visible(False)

        canvas = pygame.Surface((640, 480))

        width, height = screen.get_size()

        scale = min(width / 640, height / 480)

        scaled_size = (
            int(640 * scale),
            int(480 * scale),
        )

        scaled = pygame.Surface(
            scaled_size,
            depth=canvas.get_bitsize(),
        )

        offset = (
            (width - scaled_size[0]) // 2,
            (height - scaled_size[1]) // 2,
        )

        font = pygame.font.Font(None, 48)
        small = pygame.font.Font(None, 26)
        clock = pygame.time.Clock()

        print("=== JeepOS Display Compatibility Test ===")
        print(f"Driver: {pygame.display.get_driver()}")
        print(f"Requested mode: {args.width}x{args.height}")
        print(f"Actual mode: {width}x{height}")
        print("Canvas: 640x480")
        print(f"Scaled canvas: {scaled_size}")
        print(f"Static image: {args.static}")
        print(f"Target FPS: {args.fps}")
        print(f"Duration: {args.duration}s")

        started = time.monotonic()
        frames = 0
        running = True

        while running:
            elapsed = time.monotonic() - started

            if elapsed >= args.duration:
                break

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False

                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        running = False

            if not args.static or frames == 0:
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
                    title.get_rect(center=(320, 65)),
                )

                pygame.draw.circle(
                    canvas,
                    (80, 90, 85),
                    (320, 240),
                    130,
                    4,
                )

                angle = (
                    0 if args.static
                    else elapsed * 2
                )

                endpoint = (
                    320 + math.cos(angle) * 115,
                    240 + math.sin(angle) * 115,
                )

                pygame.draw.line(
                    canvas,
                    (70, 220, 110),
                    (320, 240),
                    endpoint,
                    6,
                )

                lines = [
                    f"HDMI: {width} x {height}",
                    "Canvas: 640 x 480",
                    "STATIC TEST" if args.static
                    else f"Elapsed: {elapsed:.1f}s",
                ]

                for i, line in enumerate(lines):
                    text = small.render(
                        line, True, (230, 235, 230)
                    )

                    canvas.blit(
                        text,
                        text.get_rect(
                            center=(320, 385 + i * 25)
                        ),
                    )

                pygame.transform.scale(
                    canvas, scaled_size, scaled
                )

                screen.fill((0, 0, 0))
                screen.blit(scaled, offset)

                pygame.display.flip()
                frames += 1

            clock.tick(args.fps)

        total = time.monotonic() - started

        print(f"Frames presented: {frames}")
        print(f"Elapsed: {total:.2f}s")
        print(f"Average presentation FPS: {frames/total:.2f}")

    except KeyboardInterrupt:
        print("\nTest interrupted.")

    finally:
        pygame.quit()


if __name__ == "__main__":
    main()
