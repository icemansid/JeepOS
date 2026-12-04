import os
import math
import time

os.environ["SDL_VIDEODRIVER"] = "kmsdrm"
os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"

import pygame


WIDTH = 640
HEIGHT = 480
FPS = 30
DURATION = 30

BLACK = (8, 12, 10)
GREEN = (70, 220, 110)
WHITE = (230, 235, 230)
GRAY = (80, 90, 85)


def main():
    pygame.display.init()
    pygame.font.init()

    try:
        screen = pygame.display.set_mode(
            (WIDTH, HEIGHT),
            pygame.FULLSCREEN,
        )

        pygame.mouse.set_visible(False)

        clock = pygame.time.Clock()

        title_font = pygame.font.Font(None, 42)
        value_font = pygame.font.Font(None, 80)
        label_font = pygame.font.Font(None, 26)

        print("=== JeepOS Native Display Test ===")
        print(f"Driver: {pygame.display.get_driver()}")
        print(f"Resolution: {screen.get_size()}")
        print(f"Target FPS: {FPS}")
        print(f"Duration: {DURATION} seconds")
        print("Press ESC or Ctrl+C to exit.")

        started = time.monotonic()
        frames = 0
        running = True

        while running:
            elapsed = time.monotonic() - started

            if elapsed >= DURATION:
                break

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False

                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        running = False

            screen.fill(BLACK)

            title = title_font.render(
                "JeepOS", True, GREEN
            )

            screen.blit(
                title,
                title.get_rect(center=(320, 40)),
            )

            center = (320, 240)
            radius = 150

            pygame.draw.circle(
                screen, GRAY, center, radius, 4
            )

            for i in range(21):
                angle = math.radians(135 + i * 13.5)

                start = (
                    center[0] + math.cos(angle) * 125,
                    center[1] + math.sin(angle) * 125,
                )

                end = (
                    center[0] + math.cos(angle) * 140,
                    center[1] + math.sin(angle) * 140,
                )

                pygame.draw.line(
                    screen, WHITE, start, end, 3
                )

            speed = 50 + 50 * math.sin(elapsed)

            angle = math.radians(
                135 + speed / 100 * 270
            )

            needle = (
                center[0] + math.cos(angle) * 115,
                center[1] + math.sin(angle) * 115,
            )

            pygame.draw.line(
                screen, GREEN, center, needle, 6
            )

            pygame.draw.circle(
                screen, GREEN, center, 8
            )

            value = value_font.render(
                f"{speed:.0f}", True, WHITE
            )

            screen.blit(
                value,
                value.get_rect(center=(320, 320)),
            )

            label = label_font.render(
                "MPH", True, GREEN
            )

            screen.blit(
                label,
                label.get_rect(center=(320, 365)),
            )

            footer = label_font.render(
                f"KMSDRM | {clock.get_fps():.1f} FPS",
                True,
                WHITE,
            )

            screen.blit(
                footer,
                footer.get_rect(center=(320, 420)),
            )

            countdown = label_font.render(
                f"Test ends in {max(0, DURATION-elapsed):.0f}s",
                True,
                GRAY,
            )

            screen.blit(
                countdown,
                countdown.get_rect(center=(320, 450)),
            )

            pygame.display.flip()

            frames += 1
            clock.tick(FPS)

        total = time.monotonic() - started

        print(f"Frames rendered: {frames}")
        print(f"Elapsed: {total:.2f} seconds")
        print(f"Average FPS: {frames / total:.2f}")
        print("Native display test completed.")

    except KeyboardInterrupt:
        print("\nDisplay test interrupted.")

    finally:
        pygame.quit()


if __name__ == "__main__":
    main()
