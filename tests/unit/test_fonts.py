"""Automated tests for JeepOS font management."""

import unittest

from src.display.fonts import FontManager

import pygame


class TestFontManager(unittest.TestCase):

    def setUp(self):
        self.fonts = FontManager(max_cache_size=3)
        self.color = (70, 220, 110)

    def tearDown(self):
        self.fonts.clear()
        pygame.font.quit()

    def test_initialization(self):
        self.assertTrue(pygame.font.get_init())

    def test_invalid_cache_size(self):
        with self.assertRaises(ValueError):
            FontManager(max_cache_size=0)

    def test_invalid_font_size(self):
        with self.assertRaises(ValueError):
            self.fonts.get_font(0)

    def test_font_creation(self):
        font = self.fonts.get_font(32)

        self.assertIsInstance(font, pygame.font.Font)

    def test_font_reuse(self):
        first = self.fonts.get_font(32)
        second = self.fonts.get_font(32)

        self.assertIs(first, second)

    def test_different_font_sizes(self):
        first = self.fonts.get_font(32)
        second = self.fonts.get_font(64)

        self.assertIsNot(first, second)

    def test_bold_font(self):
        normal = self.fonts.get_font(32)
        bold = self.fonts.get_font(32, bold=True)

        self.assertIsNot(normal, bold)
        self.assertTrue(bold.get_bold())
        self.assertFalse(normal.get_bold())

    def test_italic_font(self):
        font = self.fonts.get_font(32, italic=True)

        self.assertTrue(font.get_italic())

    def test_text_rendering(self):
        surface = self.fonts.render(
            "JeepOS", 32, self.color
        )

        self.assertIsInstance(surface, pygame.Surface)
        self.assertGreater(surface.get_width(), 0)
        self.assertGreater(surface.get_height(), 0)

    def test_numeric_text(self):
        first = self.fonts.render(
            42, 32, self.color
        )

        second = self.fonts.render(
            "42", 32, self.color
        )

        self.assertIs(first, second)

    def test_text_cache_reuse(self):
        first = self.fonts.render(
            "MPH", 32, self.color
        )

        second = self.fonts.render(
            "MPH", 32, self.color
        )

        self.assertIs(first, second)

    def test_different_colors(self):
        first = self.fonts.render(
            "MPH", 32, self.color
        )

        second = self.fonts.render(
            "MPH", 32, (255, 255, 255)
        )

        self.assertIsNot(first, second)

    def test_different_text_styles(self):
        first = self.fonts.render(
            "MPH", 32, self.color
        )

        second = self.fonts.render(
            "MPH", 32, self.color, bold=True
        )

        self.assertIsNot(first, second)

    def test_cache_bypass(self):
        first = self.fonts.render(
            "MPH", 32, self.color, cache=False
        )

        second = self.fonts.render(
            "MPH", 32, self.color, cache=False
        )

        self.assertIsNot(first, second)

        stats = self.fonts.statistics()

        self.assertEqual(stats["cached_text"], 0)
        self.assertEqual(stats["hits"], 0)
        self.assertEqual(stats["misses"], 0)

    def test_cache_statistics(self):
        for _ in range(10):
            self.fonts.render(
                "JeepOS", 32, self.color
            )

        stats = self.fonts.statistics()

        self.assertEqual(stats["hits"], 9)
        self.assertEqual(stats["misses"], 1)
        self.assertEqual(stats["hit_rate"], 90.0)

    def test_cache_size_limit(self):
        for value in range(10):
            self.fonts.render(
                value, 32, self.color
            )

        stats = self.fonts.statistics()

        self.assertEqual(stats["cached_text"], 3)
        self.assertEqual(stats["evictions"], 7)

    def test_lru_eviction(self):
        first = self.fonts.render(
            "A", 32, self.color
        )

        second = self.fonts.render(
            "B", 32, self.color
        )

        self.fonts.render("C", 32, self.color)

        # Refresh A, making B the oldest entry.
        self.fonts.render("A", 32, self.color)

        # Adding D should evict B.
        self.fonts.render("D", 32, self.color)

        self.assertIs(
            first,
            self.fonts.render("A", 32, self.color),
        )

        self.assertIsNot(
            second,
            self.fonts.render("B", 32, self.color),
        )

    def test_clear_text_cache(self):
        self.fonts.render(
            "JeepOS", 32, self.color
        )

        self.fonts.clear_text_cache()

        stats = self.fonts.statistics()

        self.assertEqual(stats["cached_text"], 0)
        self.assertEqual(stats["fonts"], 1)

    def test_clear_all(self):
        self.fonts.render(
            "JeepOS", 32, self.color
        )

        self.fonts.clear()

        stats = self.fonts.statistics()

        self.assertEqual(stats["fonts"], 0)
        self.assertEqual(stats["cached_text"], 0)
        self.assertEqual(stats["hits"], 0)
        self.assertEqual(stats["misses"], 0)
        self.assertEqual(stats["evictions"], 0)

    def test_text_measurement(self):
        width, height = self.fonts.measure(
            "JeepOS", 32
        )

        self.assertGreater(width, 0)
        self.assertGreater(height, 0)

    def test_larger_font_measurement(self):
        small = self.fonts.measure("JeepOS", 16)
        large = self.fonts.measure("JeepOS", 64)

        self.assertGreater(large[0], small[0])
        self.assertGreater(large[1], small[1])

    def test_center_alignment(self):
        target = pygame.Surface((640, 480))

        rect = self.fonts.draw(
            target,
            "JeepOS",
            (320, 240),
            32,
            self.color,
            align="center",
        )

        self.assertEqual(rect.center, (320, 240))

    def test_top_left_alignment(self):
        target = pygame.Surface((640, 480))

        rect = self.fonts.draw(
            target,
            "JeepOS",
            (30, 40),
            32,
            self.color,
        )

        self.assertEqual(rect.topleft, (30, 40))

    def test_invalid_alignment(self):
        target = pygame.Surface((640, 480))

        with self.assertRaises(ValueError):
            self.fonts.draw(
                target,
                "JeepOS",
                (320, 240),
                32,
                self.color,
                align="invalid",
            )


if __name__ == "__main__":
    unittest.main()
