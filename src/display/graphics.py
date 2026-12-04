"""JeepOS graphical display engine."""

import os

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame


class GraphicsDisplay:
    """Manages the graphical canvas and physical display."""

    CANVAS_WIDTH = 640
    CANVAS_HEIGHT = 480

    def __init__(
        self,
        width=1024,
        height=768,
        fps=30,
        driver="kmsdrm",
    ):
        if width <= 0 or height <= 0:
            raise ValueError("Invalid display dimensions")

        if fps <= 0:
            raise ValueError("FPS must be positive")

        self.width = width
        self.height = height
        self.fps = fps
        self.driver = driver

        self.screen = None
        self.canvas = None
        self.scaled = None
        self.clock = None
        self.offset = (0, 0)
        self.scaled_size = None

    def open(self):
        if self.screen is not None:
            return

        os.environ["SDL_VIDEODRIVER"] = self.driver
        os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

        try:
            pygame.display.init()
            pygame.font.init()

            flags = (
                0 if self.driver.lower() == "dummy"
                else pygame.FULLSCREEN
            )

            self.screen = pygame.display.set_mode(
                (self.width, self.height),
                flags,
            )

            pygame.mouse.set_visible(False)

            self.canvas = pygame.Surface(
                (self.CANVAS_WIDTH, self.CANVAS_HEIGHT)
            ).convert()

            width, height = self.screen.get_size()

            scale = min(
                width / self.CANVAS_WIDTH,
                height / self.CANVAS_HEIGHT,
            )

            self.scaled_size = (
                max(1, int(self.CANVAS_WIDTH * scale)),
                max(1, int(self.CANVAS_HEIGHT * scale)),
            )

            self.offset = (
                (width - self.scaled_size[0]) // 2,
                (height - self.scaled_size[1]) // 2,
            )

            self.scaled = pygame.Surface(
                self.scaled_size,
                depth=self.canvas.get_bitsize(),
                masks=self.canvas.get_masks(),
            )

            self.clock = pygame.time.Clock()

        except Exception:
            self.close()
            raise

    def present(self):
        if self.screen is None:
            raise RuntimeError("Display is not open")

        self.screen.fill((0, 0, 0))

        if self.canvas.get_size() == self.scaled_size:
            self.screen.blit(self.canvas, self.offset)

        else:
            pygame.transform.scale(
                self.canvas,
                self.scaled_size,
                self.scaled,
            )

            self.screen.blit(self.scaled, self.offset)

        pygame.display.flip()

    def process_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False

            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    return False

        return True

    def tick(self):
        return self.clock.tick(self.fps) / 1000.0

    def get_fps(self):
        return self.clock.get_fps()

    def information(self):
        if self.screen is None:
            raise RuntimeError("Display is not open")

        return {
            "driver": pygame.display.get_driver(),
            "resolution": self.screen.get_size(),
            "canvas": self.canvas.get_size(),
            "scaled_size": self.scaled_size,
            "offset": self.offset,
            "target_fps": self.fps,
        }

    def close(self):
        pygame.display.quit()
        pygame.font.quit()

        self.screen = None
        self.canvas = None
        self.scaled = None
        self.clock = None
        self.scaled_size = None
        self.offset = (0, 0)

    def __enter__(self):
        self.open()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
