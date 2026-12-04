import os
import time
import math

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"

import pygame


def main():
    pygame.init()

    screen = pygame.Surface((640, 480))
    font = pygame.font.Font(None, 64)

    frames = 1000
    durations = []

    print("=== JeepOS Graphics Performance ===")
    print("Resolution: 640x480")
    print(f"Frames: {frames}")
    print("Running benchmark...\n")

    started = time.perf_counter()

    for frame in range(frames):
        frame_start = time.perf_counter()

        screen.fill((8, 12, 10))

        for center in [(165, 180), (475, 180)]:
            pygame.draw.circle(
                screen, (50, 60, 55), center, 130, 8
            )

            for i in range(31):
                angle = math.radians(135 + i * 9)

                start = (
                    center[0] + math.cos(angle) * 112,
                    center[1] + math.sin(angle) * 112,
                )

                end = (
                    center[0] + math.cos(angle) * 125,
                    center[1] + math.sin(angle) * 125,
                )

                pygame.draw.line(
                    screen, (220, 230, 220), start, end, 3
                )

            angle = math.radians(135 + frame % 270)

            end = (
                center[0] + math.cos(angle) * 100,
                center[1] + math.sin(angle) * 100,
            )

            pygame.draw.line(
                screen, (70, 220, 110), center, end, 5
            )

            text = font.render(
                str(frame % 100), True, (230, 235, 230)
            )

            screen.blit(
                text,
                text.get_rect(
                    center=(center[0], center[1] + 60)
                ),
            )

        for i in range(6):
            x = 20 + (i % 3) * 205
            y = 330 + (i // 3) * 70

            pygame.draw.rect(
                screen, (25, 35, 30),
                (x, y, 190, 60),
                border_radius=5,
            )

            pygame.draw.rect(
                screen, (70, 220, 110),
                (x + 10, y + 45, frame % 170, 6),
            )

        durations.append(
            time.perf_counter() - frame_start
        )

    elapsed = time.perf_counter() - started
    fps = frames / elapsed
    average_ms = sum(durations) / frames * 1000

    print(f"Total time:       {elapsed:.3f} seconds")
    print(f"Average FPS:      {fps:.1f}")
    print(f"Average frame:    {average_ms:.2f} ms")
    print(f"Fastest frame:    {min(durations)*1000:.2f} ms")
    print(f"Slowest frame:    {max(durations)*1000:.2f} ms")
    print(f"30 FPS budget:    {1000/30:.2f} ms")
    print(f"60 FPS budget:    {1000/60:.2f} ms")

    pygame.image.save(screen, "graphics-benchmark.png")

    pygame.quit()


if __name__ == "__main__":
    main()
