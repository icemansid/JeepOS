import os
import math
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pygame


WIDTH = 640
HEIGHT = 480

BLACK = (8, 12, 10)
GREEN = (70, 220, 110)
WHITE = (230, 235, 230)
GRAY = (80, 90, 85)


def main():
    pygame.init()

    screen = pygame.Surface((WIDTH, HEIGHT))

    screen.fill(BLACK)

    title_font = pygame.font.Font(None, 36)
    value_font = pygame.font.Font(None, 90)
    label_font = pygame.font.Font(None, 24)

    title = title_font.render("JeepOS", True, GREEN)

    screen.blit(
        title,
        title.get_rect(center=(320, 30))
    )

    center = (320, 240)
    radius = 150

    pygame.draw.circle(
        screen, GRAY, center, radius, 3
    )

    pygame.draw.circle(
        screen, GREEN, center, radius - 8, 2
    )

    for i in range(11):
        angle = math.radians(135 + i * 27)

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

    speed = value_font.render("42", True, WHITE)

    screen.blit(
        speed,
        speed.get_rect(center=(320, 225))
    )

    label = label_font.render("MPH", True, GREEN)

    screen.blit(
        label,
        label.get_rect(center=(320, 280))
    )

    footer = label_font.render(
        "2004 Jeep Wrangler | GRAPHICS TEST",
        True,
        WHITE,
    )

    screen.blit(
        footer,
        footer.get_rect(center=(320, 450))
    )

    output = Path("graphics-test.png")

    pygame.image.save(screen, str(output))

    print("=== JeepOS Graphics Test ===")
    print(f"Pygame: {pygame.version.ver}")
    print(f"SDL: {pygame.get_sdl_version()}")
    print(f"Resolution: {WIDTH}x{HEIGHT}")
    print(f"Video driver: {pygame.display.get_driver()}")
    print(f"Output: {output.resolve()}")
    print("Graphics rendering successful.")

    pygame.quit()


if __name__ == "__main__":
    main()
