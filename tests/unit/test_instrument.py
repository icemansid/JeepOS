"""Automated tests for JeepOS digital instruments."""

import math
import unittest
from unittest.mock import patch

from src.display.instrument import (
    DigitalInstrument,
    InstrumentConfig,
)
from src.display.fonts import FontManager
from src.display.theme import DAY, NIGHT
from src.obd.telemetry import SensorStatus

import pygame


class TestInstrumentConfig(unittest.TestCase):

    def test_default_configuration(self):
        config = InstrumentConfig("Load", "%")

        self.assertEqual(config.minimum, 0)
        self.assertEqual(config.maximum, 100)
        self.assertEqual(config.decimals, 0)
        self.assertTrue(config.show_bar)
        self.assertFalse(config.signed_timing)

    def test_invalid_range(self):
        with self.assertRaises(ValueError):
            InstrumentConfig("Load", "%", maximum=0)

    def test_invalid_minimum(self):
        with self.assertRaises(ValueError):
            InstrumentConfig(
                "Load", "%", minimum=math.nan
            )

    def test_invalid_maximum(self):
        with self.assertRaises(ValueError):
            InstrumentConfig(
                "Load", "%", maximum=math.inf
            )

    def test_invalid_precision(self):
        with self.assertRaises(ValueError):
            InstrumentConfig("Load", "%", decimals=-1)

    def test_invalid_threshold(self):
        with self.assertRaises(ValueError):
            InstrumentConfig(
                "Load", "%", warning_high=110
            )

    def test_invalid_low_threshold_order(self):
        with self.assertRaises(ValueError):
            InstrumentConfig(
                "Load", "%",
                warning_low=10,
                critical_low=20,
            )

    def test_invalid_high_threshold_order(self):
        with self.assertRaises(ValueError):
            InstrumentConfig(
                "Load", "%",
                warning_high=90,
                critical_high=80,
            )

    def test_overlapping_thresholds(self):
        with self.assertRaises(ValueError):
            InstrumentConfig(
                "Load", "%",
                warning_low=60,
                warning_high=50,
            )


class TestDigitalInstrument(unittest.TestCase):

    def setUp(self):
        self.fonts = FontManager()

        self.config = InstrumentConfig(
            "BATTERY", "V",
            minimum=0,
            maximum=16,
            decimals=1,
            warning_low=12,
            critical_low=11,
            warning_high=15,
            critical_high=15.5,
        )

        self.instrument = DigitalInstrument(
            config=self.config,
            rect=(30, 30, 188, 90),
            fonts=self.fonts,
            theme=NIGHT,
        )

        self.target = pygame.Surface((640, 480))

    def tearDown(self):
        self.fonts.clear()
        pygame.font.quit()

    def test_initial_state(self):
        self.assertIsNone(self.instrument.value)
        self.assertEqual(
            self.instrument.status,
            SensorStatus.UNAVAILABLE,
        )

    def test_invalid_width(self):
        with self.assertRaises(ValueError):
            DigitalInstrument(
                self.config,
                (0, 0, 80, 90),
                self.fonts,
            )

    def test_invalid_height(self):
        with self.assertRaises(ValueError):
            DigitalInstrument(
                self.config,
                (0, 0, 188, 40),
                self.fonts,
            )

    def test_set_value(self):
        self.instrument.set_value(14.2)

        self.assertEqual(self.instrument.value, 14.2)
        self.assertEqual(
            self.instrument.status,
            SensorStatus.FRESH,
        )

    def test_missing_value(self):
        self.instrument.set_value(None)

        self.assertIsNone(self.instrument.value)
        self.assertEqual(
            self.instrument.status,
            SensorStatus.UNAVAILABLE,
        )

    def test_nonfinite_values(self):
        for value in (math.nan, math.inf, -math.inf):
            with self.subTest(value=value):
                self.instrument.set_value(value)

                self.assertIsNone(self.instrument.value)
                self.assertEqual(
                    self.instrument.status,
                    SensorStatus.UNAVAILABLE,
                )

    def test_stale_value(self):
        self.instrument.set_value(
            14.2, SensorStatus.STALE
        )

        self.assertEqual(self.instrument.value, 14.2)
        self.assertEqual(
            self.instrument.severity(), "stale"
        )

    def test_unsupported_value(self):
        self.instrument.set_value(
            14.2, SensorStatus.UNSUPPORTED
        )

        self.assertIsNone(self.instrument.value)
        self.assertEqual(
            self.instrument.severity(), "unsupported"
        )

    def test_unavailable_status(self):
        self.instrument.set_value(
            14.2, SensorStatus.UNAVAILABLE
        )

        self.assertIsNone(self.instrument.value)

    def test_normal_progress(self):
        self.instrument.set_value(8)

        self.assertAlmostEqual(
            self.instrument.progress(), 0.5
        )

    def test_progress_below_minimum(self):
        self.instrument.set_value(-1)

        self.assertEqual(
            self.instrument.progress(), 0
        )

    def test_progress_above_maximum(self):
        self.instrument.set_value(20)

        self.assertEqual(
            self.instrument.progress(), 1
        )

    def test_progress_without_value(self):
        self.assertEqual(
            self.instrument.progress(), 0
        )

    def test_progress_nonzero_minimum(self):
        instrument = DigitalInstrument(
            InstrumentConfig(
                "Temperature", "F",
                minimum=100,
                maximum=300,
            ),
            (30, 30, 188, 90),
            self.fonts,
        )

        instrument.set_value(200)

        self.assertAlmostEqual(
            instrument.progress(), 0.5
        )

    def test_normal_severity(self):
        self.instrument.set_value(14.2)

        self.assertEqual(
            self.instrument.severity(), "normal"
        )

    def test_low_warning(self):
        self.instrument.set_value(12)

        self.assertEqual(
            self.instrument.severity(), "warning"
        )

    def test_low_critical(self):
        self.instrument.set_value(11)

        self.assertEqual(
            self.instrument.severity(), "critical"
        )

    def test_high_warning(self):
        self.instrument.set_value(15)

        self.assertEqual(
            self.instrument.severity(), "warning"
        )

    def test_high_critical(self):
        self.instrument.set_value(15.5)

        self.assertEqual(
            self.instrument.severity(), "critical"
        )

    def test_stale_overrides_threshold(self):
        self.instrument.set_value(
            16, SensorStatus.STALE
        )

        self.assertEqual(
            self.instrument.severity(), "stale"
        )

    def test_indicator_colors(self):
        cases = [
            (14.2, SensorStatus.FRESH, NIGHT.primary),
            (12, SensorStatus.FRESH, NIGHT.warning),
            (11, SensorStatus.FRESH, NIGHT.danger),
            (14.2, SensorStatus.STALE, NIGHT.warning),
            (None, SensorStatus.UNAVAILABLE,
             NIGHT.unavailable),
            (None, SensorStatus.UNSUPPORTED,
             NIGHT.unavailable),
        ]

        for value, status, color in cases:
            with self.subTest(value=value, status=status):
                self.instrument.set_value(value, status)

                self.assertEqual(
                    self.instrument.indicator_color(),
                    color,
                )

    def test_theme_switch(self):
        self.instrument.set_theme(DAY)
        self.instrument.set_value(14.2)

        self.assertIs(self.instrument.theme, DAY)
        self.assertEqual(
            self.instrument.indicator_color(),
            DAY.primary,
        )

    def test_formatted_value(self):
        self.instrument.set_value(14.24)

        self.assertEqual(
            self.instrument.formatted_value(),
            "14.2",
        )

    def test_formatted_missing_value(self):
        self.assertEqual(
            self.instrument.formatted_value(),
            "--",
        )

    def test_formatted_unit(self):
        self.assertEqual(
            self.instrument.formatted_unit(),
            "V",
        )

    def test_status_text(self):
        self.instrument.set_value(14.2)
        self.assertEqual(self.instrument.status_text(), "")

        self.instrument.set_value(12)
        self.assertEqual(
            self.instrument.status_text(), "WARNING"
        )

        self.instrument.set_value(11)
        self.assertEqual(
            self.instrument.status_text(), "CRITICAL"
        )

    def test_render_all_sensor_states(self):
        for status in SensorStatus:
            with self.subTest(status=status):
                self.target.fill(NIGHT.background)
                self.instrument.set_value(14.2, status)
                self.instrument.draw(self.target)

    def test_render_both_themes(self):
        for theme in (DAY, NIGHT):
            with self.subTest(theme=theme.name):
                self.instrument.set_theme(theme)
                self.instrument.set_value(14.2)
                self.instrument.draw(self.target)

    def test_fixed_unit_position(self):
        positions = []

        for value in (9.8, 12.1, 14.4, 15.5, None):
            self.instrument.set_value(value)

            with patch.object(
                self.fonts,
                "draw",
                wraps=self.fonts.draw,
            ) as draw:
                self.instrument.draw(self.target)

                unit_call = next(
                    call for call in draw.call_args_list
                    if call.args[1] == "V"
                )

                positions.append(unit_call.args[2])

        self.assertEqual(len(set(positions)), 1)

    def test_fixed_value_font_size(self):
        sizes = []

        for value in (9.8, 12.1, 14.4, 15.5, None):
            self.instrument.set_value(value)

            with patch.object(
                self.fonts,
                "draw",
                wraps=self.fonts.draw,
            ) as draw:
                self.instrument.draw(self.target)

                value_call = next(
                    call for call in draw.call_args_list
                    if call.args[1]
                    == self.instrument.formatted_value()
                )

                sizes.append(value_call.args[3])

        self.assertEqual(len(set(sizes)), 1)

    def test_overflow_protection(self):
        self.instrument.set_value(123456789)

        with patch.object(
            self.fonts,
            "draw",
            wraps=self.fonts.draw,
        ) as draw:
            self.instrument.draw(self.target)

            labels = [
                call.args[1]
                for call in draw.call_args_list
            ]

        self.assertIn("OVR", labels)

        self.assertEqual(
            self.instrument.value,
            123456789,
        )


class TestIgnitionTiming(unittest.TestCase):

    def setUp(self):
        self.fonts = FontManager()

        self.instrument = DigitalInstrument(
            InstrumentConfig(
                "IGNITION TIMING", "°",
                minimum=-30,
                maximum=60,
                signed_timing=True,
                show_bar=False,
            ),
            (30, 30, 188, 90),
            self.fonts,
        )

    def tearDown(self):
        self.fonts.clear()
        pygame.font.quit()

    def test_advanced_timing(self):
        self.instrument.set_value(12)

        self.assertEqual(
            self.instrument.formatted_value(), "12"
        )

        self.assertEqual(
            self.instrument.formatted_unit(), "° BTDC"
        )

    def test_retarded_timing(self):
        self.instrument.set_value(-8)

        self.assertEqual(
            self.instrument.formatted_value(), "8"
        )

        self.assertEqual(
            self.instrument.formatted_unit(), "° ATDC"
        )

    def test_zero_timing(self):
        self.instrument.set_value(0)

        self.assertEqual(
            self.instrument.formatted_value(), "0"
        )

        self.assertEqual(
            self.instrument.formatted_unit(), "° TDC"
        )

    def test_missing_timing(self):
        self.assertEqual(
            self.instrument.formatted_value(), "--"
        )

        self.assertEqual(
            self.instrument.formatted_unit(), "°"
        )

    def test_fixed_timing_unit_position(self):
        target = pygame.Surface((640, 480))
        positions = []

        for value in (12, -8, 0, None):
            self.instrument.set_value(value)

            with patch.object(
                self.fonts,
                "draw",
                wraps=self.fonts.draw,
            ) as draw:
                self.instrument.draw(target)

                unit_call = next(
                    call for call in draw.call_args_list
                    if call.args[1]
                    == self.instrument.formatted_unit()
                )

                positions.append(unit_call.args[2])

        self.assertEqual(len(set(positions)), 1)

    def test_render_without_progress_bar(self):
        target = pygame.Surface((640, 480))

        self.instrument.set_value(12)
        self.instrument.draw(target)

        pixel = target.get_at((100, 114))

        self.assertEqual(
            tuple(pixel)[:3],
            NIGHT.panel,
        )


if __name__ == "__main__":
    unittest.main()
