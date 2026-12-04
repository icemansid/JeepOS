"""Automated tests for the JeepOS graphics engine."""

import os
import unittest

from src.display.graphics import GraphicsDisplay

import pygame


class TestGraphicsDisplay(unittest.TestCase):

    def setUp(self):
        self.previous_driver = os.environ.get(
            "SDL_VIDEODRIVER"
        )

        self.display = GraphicsDisplay(
            width=640,
            height=480,
            driver="dummy",
        )

    def tearDown(self):
        self.display.close()

        if self.previous_driver is None:
            os.environ.pop("SDL_VIDEODRIVER", None)
        else:
            os.environ["SDL_VIDEODRIVER"] = (
                self.previous_driver
            )

    def test_default_configuration(self):
        display = GraphicsDisplay()

        self.assertEqual(display.width, 1024)
        self.assertEqual(display.height, 768)
        self.assertEqual(display.fps, 30)
        self.assertEqual(display.driver, "kmsdrm")

    def test_invalid_width(self):
        with self.assertRaises(ValueError):
            GraphicsDisplay(width=0)

    def test_invalid_height(self):
        with self.assertRaises(ValueError):
            GraphicsDisplay(height=-1)

    def test_invalid_fps(self):
        with self.assertRaises(ValueError):
            GraphicsDisplay(fps=0)

    def test_initialization(self):
        self.display.open()

        self.assertIsNotNone(self.display.screen)
        self.assertIsNotNone(self.display.canvas)
        self.assertIsNotNone(self.display.clock)

        self.assertEqual(
            pygame.display.get_driver().lower(),
            "dummy",
        )

    def test_native_canvas_dimensions(self):
        self.display.open()

        self.assertEqual(
            self.display.canvas.get_size(),
            (640, 480),
        )

        self.assertEqual(
            self.display.scaled_size,
            (640, 480),
        )

        self.assertEqual(self.display.offset, (0, 0))

    def test_proportional_scaling(self):
        self.display.width = 1024
        self.display.height = 768
        self.display.open()

        self.assertEqual(
            self.display.scaled_size,
            (1024, 768),
        )

        self.assertEqual(self.display.offset, (0, 0))

    def test_widescreen_pillarboxing(self):
        self.display.width = 1280
        self.display.height = 720
        self.display.open()

        self.assertEqual(
            self.display.scaled_size,
            (960, 720),
        )

        self.assertEqual(
            self.display.offset,
            (160, 0),
        )

    def test_portrait_letterboxing(self):
        self.display.width = 480
        self.display.height = 640
        self.display.open()

        self.assertEqual(
            self.display.scaled_size,
            (480, 360),
        )

        self.assertEqual(
            self.display.offset,
            (0, 140),
        )

    def test_frame_presentation(self):
        self.display.open()

        color = (70, 220, 110)

        self.display.canvas.fill(color)
        self.display.present()

        pixel = self.display.screen.get_at((320, 240))

        self.assertEqual(tuple(pixel)[:3], color)

    def test_scaled_frame_presentation(self):
        self.display.width = 1024
        self.display.height = 768
        self.display.open()

        color = (70, 220, 110)

        self.display.canvas.fill(color)
        self.display.present()

        pixel = self.display.screen.get_at((512, 384))

        self.assertEqual(tuple(pixel)[:3], color)

    def test_pillarbox_color(self):
        self.display.width = 1280
        self.display.height = 720
        self.display.open()

        color = (70, 220, 110)

        self.display.canvas.fill(color)
        self.display.present()

        left = self.display.screen.get_at((0, 360))
        center = self.display.screen.get_at((640, 360))
        right = self.display.screen.get_at((1279, 360))

        self.assertEqual(tuple(left)[:3], (0, 0, 0))
        self.assertEqual(tuple(center)[:3], color)
        self.assertEqual(tuple(right)[:3], (0, 0, 0))

    def test_present_before_open(self):
        with self.assertRaises(RuntimeError):
            self.display.present()

    def test_information_before_open(self):
        with self.assertRaises(RuntimeError):
            self.display.information()

    def test_display_information(self):
        self.display.open()

        info = self.display.information()

        self.assertEqual(info["driver"], "dummy")
        self.assertEqual(info["resolution"], (640, 480))
        self.assertEqual(info["canvas"], (640, 480))
        self.assertEqual(info["target_fps"], 30)

    def test_normal_event_processing(self):
        self.display.open()
        pygame.event.clear()

        self.assertTrue(self.display.process_events())

    def test_escape_event(self):
        self.display.open()
        pygame.event.clear()

        pygame.event.post(
            pygame.event.Event(
                pygame.KEYDOWN,
                key=pygame.K_ESCAPE,
            )
        )

        self.assertFalse(self.display.process_events())

    def test_quit_event(self):
        self.display.open()
        pygame.event.clear()

        pygame.event.post(
            pygame.event.Event(pygame.QUIT)
        )

        self.assertFalse(self.display.process_events())

    def test_repeated_open(self):
        self.display.open()

        original_canvas = self.display.canvas

        self.display.open()

        self.assertIs(
            self.display.canvas,
            original_canvas,
        )

    def test_cleanup(self):
        self.display.open()
        self.display.close()

        self.assertIsNone(self.display.screen)
        self.assertIsNone(self.display.canvas)
        self.assertIsNone(self.display.scaled)
        self.assertIsNone(self.display.clock)
        self.assertIsNone(self.display.scaled_size)

        self.assertFalse(pygame.display.get_init())

    def test_repeated_cleanup(self):
        self.display.open()
        self.display.close()
        self.display.close()

        self.assertIsNone(self.display.screen)

    def test_reopen_after_cleanup(self):
        self.display.open()
        self.display.close()
        self.display.open()

        self.assertIsNotNone(self.display.screen)

    def test_context_manager(self):
        with self.display as display:
            self.assertIsNotNone(display.screen)

        self.assertIsNone(self.display.screen)

    def test_context_manager_exception(self):
        with self.assertRaises(RuntimeError):
            with self.display:
                raise RuntimeError("Test exception")

        self.assertIsNone(self.display.screen)
        self.assertFalse(pygame.display.get_init())

    def test_frame_timing(self):
        self.display.open()

        elapsed = self.display.tick()

        self.assertGreaterEqual(elapsed, 0)
        self.assertGreaterEqual(self.display.get_fps(), 0)


if __name__ == "__main__":
    unittest.main()
