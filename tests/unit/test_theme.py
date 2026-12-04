"""Automated tests for JeepOS dashboard themes."""

import unittest
from dataclasses import fields, FrozenInstanceError

from src.display.theme import (
    Theme,
    DAY,
    NIGHT,
    THEMES,
    DEFAULT_THEME,
    TYPOGRAPHY,
    LAYOUT,
    get_theme,
)


class TestTheme(unittest.TestCase):

    def test_default_theme(self):
        self.assertIs(DEFAULT_THEME, NIGHT)

    def test_day_theme(self):
        self.assertIs(get_theme("day"), DAY)

    def test_night_theme(self):
        self.assertIs(get_theme("night"), NIGHT)

    def test_default_lookup(self):
        self.assertIs(get_theme(), NIGHT)

    def test_case_insensitive_lookup(self):
        self.assertIs(get_theme("DAY"), DAY)

    def test_whitespace_normalization(self):
        self.assertIs(get_theme(" night "), NIGHT)

    def test_invalid_theme(self):
        with self.assertRaises(ValueError):
            get_theme("invalid")

    def test_available_themes(self):
        self.assertEqual(
            set(THEMES),
            {"day", "night"},
        )

    def test_valid_rgb_colors(self):
        for theme in THEMES.values():
            for field in fields(Theme):
                if field.name == "name":
                    continue

                with self.subTest(
                    theme=theme.name,
                    color=field.name,
                ):
                    color = getattr(theme, field.name)

                    self.assertIsInstance(color, tuple)
                    self.assertEqual(len(color), 3)

                    for component in color:
                        self.assertIsInstance(component, int)
                        self.assertGreaterEqual(component, 0)
                        self.assertLessEqual(component, 255)

    def test_distinct_themes(self):
        self.assertNotEqual(
            DAY.background,
            NIGHT.background,
        )

        self.assertNotEqual(
            DAY.primary,
            NIGHT.primary,
        )

    def test_shared_warning_colors(self):
        self.assertEqual(DAY.warning, NIGHT.warning)
        self.assertEqual(DAY.danger, NIGHT.danger)

    def test_immutable_theme(self):
        with self.assertRaises(FrozenInstanceError):
            NIGHT.name = "modified"

    def test_canvas_dimensions(self):
        self.assertEqual(LAYOUT.width, 640)
        self.assertEqual(LAYOUT.height, 480)

    def test_positive_layout_values(self):
        for field in fields(LAYOUT):
            self.assertGreater(
                getattr(LAYOUT, field.name),
                0,
            )

    def test_positive_font_sizes(self):
        for field in fields(TYPOGRAPHY):
            self.assertGreater(
                getattr(TYPOGRAPHY, field.name),
                0,
            )

    def test_typography_hierarchy(self):
        self.assertGreater(
            TYPOGRAPHY.gauge_value,
            TYPOGRAPHY.gauge_unit,
        )

        self.assertGreater(
            TYPOGRAPHY.instrument_value,
            TYPOGRAPHY.instrument_label,
        )


if __name__ == "__main__":
    unittest.main()
