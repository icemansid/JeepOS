"""Automated tests for JeepOS analog gauges."""

import math
import unittest

from src.display.gauge import AnalogGauge, GaugeConfig
from src.display.fonts import FontManager
from src.display.theme import DAY, NIGHT
from src.obd.telemetry import SensorStatus

import pygame


class TestGaugeConfig(unittest.TestCase):

    def test_default_range(self):
        config = GaugeConfig("Speed", "MPH")
        self.assertEqual(config.minimum, 0)
        self.assertEqual(config.maximum, 100)

    def test_invalid_range(self):
        with self.assertRaises(ValueError):
            GaugeConfig("Speed", "MPH", maximum=0)

    def test_invalid_minimum(self):
        with self.assertRaises(ValueError):
            GaugeConfig("Speed", "MPH", minimum=math.nan)

    def test_invalid_maximum(self):
        with self.assertRaises(ValueError):
            GaugeConfig("Speed", "MPH", maximum=math.inf)

    def test_invalid_major_intervals(self):
        with self.assertRaises(ValueError):
            GaugeConfig("Speed", "MPH", major_intervals=0)

    def test_invalid_minor_intervals(self):
        with self.assertRaises(ValueError):
            GaugeConfig("Speed", "MPH", minor_intervals=0)

    def test_invalid_sweep(self):
        with self.assertRaises(ValueError):
            GaugeConfig("Speed", "MPH", sweep_angle=361)

    def test_invalid_divisor(self):
        with self.assertRaises(ValueError):
            GaugeConfig("Speed", "MPH", label_divisor=0)

    def test_invalid_smoothing(self):
        with self.assertRaises(ValueError):
            GaugeConfig("Speed", "MPH", smoothing=0)

    def test_invalid_precision(self):
        with self.assertRaises(ValueError):
            GaugeConfig("Speed", "MPH", decimals=-1)

    def test_invalid_threshold(self):
        with self.assertRaises(ValueError):
            GaugeConfig("Speed", "MPH", warning_at=110)

    def test_invalid_threshold_order(self):
        with self.assertRaises(ValueError):
            GaugeConfig(
                "Speed", "MPH",
                warning_at=90,
                critical_at=80,
            )


class TestAnalogGauge(unittest.TestCase):

    def setUp(self):
        self.fonts = FontManager()

        self.config = GaugeConfig(
            label="ENGINE SPEED",
            unit="RPM",
            maximum=6000,
            major_intervals=6,
            minor_intervals=5,
            label_divisor=1000,
            warning_at=4500,
            critical_at=5500,
        )

        self.gauge = AnalogGauge(
            config=self.config,
            center=(170, 225),
            radius=125,
            fonts=self.fonts,
            theme=NIGHT,
        )

    def tearDown(self):
        self.fonts.clear()
        pygame.font.quit()

    def test_initial_state(self):
        self.assertIsNone(self.gauge.value)
        self.assertEqual(self.gauge.display_value, 0)
        self.assertEqual(
            self.gauge.status,
            SensorStatus.UNAVAILABLE,
        )

    def test_invalid_radius(self):
        with self.assertRaises(ValueError):
            AnalogGauge(
                self.config,
                (170, 225),
                30,
                self.fonts,
            )

    def test_minimum_angle(self):
        self.assertAlmostEqual(
            self.gauge.value_to_angle(0), 135
        )

    def test_midpoint_angle(self):
        self.assertAlmostEqual(
            self.gauge.value_to_angle(3000), 270
        )

    def test_maximum_angle(self):
        self.assertAlmostEqual(
            self.gauge.value_to_angle(6000), 405
        )

    def test_clamp_below_minimum(self):
        self.assertEqual(self.gauge.clamp(-100), 0)

    def test_clamp_above_maximum(self):
        self.assertEqual(self.gauge.clamp(7000), 6000)

    def test_nonzero_minimum(self):
        gauge = AnalogGauge(
            GaugeConfig(
                "Temperature", "F",
                minimum=100,
                maximum=300,
            ),
            (170, 225),
            125,
            self.fonts,
        )

        self.assertEqual(gauge.value_to_angle(100), 135)
        self.assertEqual(gauge.value_to_angle(200), 270)
        self.assertEqual(gauge.value_to_angle(300), 405)

    def test_point_calculation(self):
        self.assertEqual(
            self.gauge.point(0, 100),
            (270, 225),
        )

        self.assertEqual(
            self.gauge.point(90, 100),
            (170, 325),
        )

    def test_set_value(self):
        self.gauge.set_value(2150)

        self.assertEqual(self.gauge.value, 2150)
        self.assertEqual(self.gauge.target_value, 2150)
        self.assertEqual(
            self.gauge.status,
            SensorStatus.FRESH,
        )

    def test_out_of_range_value(self):
        self.gauge.set_value(7000)

        self.assertEqual(self.gauge.value, 7000)
        self.assertEqual(self.gauge.target_value, 6000)

    def test_missing_value(self):
        self.gauge.set_value(None)

        self.assertIsNone(self.gauge.value)
        self.assertEqual(
            self.gauge.status,
            SensorStatus.UNAVAILABLE,
        )

    def test_nonfinite_values(self):
        for value in (math.nan, math.inf, -math.inf):
            with self.subTest(value=value):
                self.gauge.set_value(value)

                self.assertIsNone(self.gauge.value)
                self.assertEqual(
                    self.gauge.status,
                    SensorStatus.UNAVAILABLE,
                )

    def test_stale_value(self):
        self.gauge.set_value(
            2150, SensorStatus.STALE
        )

        self.assertEqual(self.gauge.value, 2150)
        self.assertEqual(
            self.gauge.indicator_color(),
            NIGHT.warning,
        )

    def test_unsupported_value(self):
        self.gauge.set_value(
            2150, SensorStatus.UNSUPPORTED
        )

        self.assertIsNone(self.gauge.value)
        self.assertEqual(
            self.gauge.status,
            SensorStatus.UNSUPPORTED,
        )

    def test_unavailable_status(self):
        self.gauge.set_value(
            2150, SensorStatus.UNAVAILABLE
        )

        self.assertIsNone(self.gauge.value)
        self.assertEqual(self.gauge.target_value, 0)

    def test_normal_color(self):
        self.gauge.set_value(2150)

        self.assertEqual(
            self.gauge.indicator_color(),
            NIGHT.gauge_needle,
        )

    def test_warning_color(self):
        self.gauge.set_value(4500)

        self.assertEqual(
            self.gauge.indicator_color(),
            NIGHT.warning,
        )

    def test_critical_color(self):
        self.gauge.set_value(5500)

        self.assertEqual(
            self.gauge.indicator_color(),
            NIGHT.danger,
        )

    def test_unavailable_color(self):
        self.assertEqual(
            self.gauge.indicator_color(),
            NIGHT.unavailable,
        )

    def test_theme_switch(self):
        self.gauge.set_theme(DAY)
        self.gauge.set_value(2150)

        self.assertIs(self.gauge.theme, DAY)
        self.assertEqual(
            self.gauge.indicator_color(),
            DAY.gauge_needle,
        )

    def test_formatted_value(self):
        self.gauge.set_value(4509)
        self.assertEqual(
            self.gauge.formatted_value(),
            "4,509",
        )

    def test_formatted_missing_value(self):
        self.assertEqual(
            self.gauge.formatted_value(),
            "--",
        )

    def test_animation_progress(self):
        self.gauge.set_value(3000)
        self.gauge.update(1 / 30)

        self.assertGreater(self.gauge.display_value, 0)
        self.assertLess(self.gauge.display_value, 3000)

    def test_animation_convergence(self):
        self.gauge.set_value(3000)

        for _ in range(120):
            self.gauge.update(1 / 30)

        self.assertAlmostEqual(
            self.gauge.display_value, 3000
        )

    def test_animation_decreasing(self):
        self.gauge.set_value(3000)
        self.gauge.update(10)

        self.gauge.set_value(1000)
        self.gauge.update(1 / 30)

        self.assertGreater(self.gauge.display_value, 1000)
        self.assertLess(self.gauge.display_value, 3000)

    def test_frame_rate_independence(self):
        self.gauge.set_value(3000)

        for _ in range(30):
            self.gauge.update(1 / 30)

        first = self.gauge.display_value

        self.gauge.display_value = 0

        for _ in range(60):
            self.gauge.update(1 / 60)

        self.assertAlmostEqual(
            first,
            self.gauge.display_value,
            places=5,
        )

    def test_zero_frame_duration(self):
        self.gauge.set_value(3000)
        self.gauge.update(0)

        self.assertEqual(self.gauge.display_value, 0)

    def test_invalid_frame_duration(self):
        for duration in (-1, math.nan, math.inf):
            with self.subTest(duration=duration):
                with self.assertRaises(ValueError):
                    self.gauge.update(duration)

    def test_render_all_sensor_states(self):
        target = pygame.Surface((640, 480))

        for status in SensorStatus:
            with self.subTest(status=status):
                target.fill(NIGHT.background)

                self.gauge.set_value(2150, status)
                self.gauge.update(1 / 30)
                self.gauge.draw(target)

    def test_render_both_themes(self):
        target = pygame.Surface((640, 480))

        for theme in (DAY, NIGHT):
            with self.subTest(theme=theme.name):
                target.fill(theme.background)

                self.gauge.set_theme(theme)
                self.gauge.set_value(2150)
                self.gauge.update(1 / 30)
                self.gauge.draw(target)

    def test_render_needle(self):
        target = pygame.Surface((640, 480))
        target.fill(NIGHT.background)

        self.gauge.set_value(3000)
        self.gauge.update(10)
        self.gauge.draw(target)

        pixel = target.get_at(self.gauge.center)

        self.assertEqual(
            tuple(pixel)[:3],
            NIGHT.gauge_needle,
        )


if __name__ == "__main__":
    unittest.main()
