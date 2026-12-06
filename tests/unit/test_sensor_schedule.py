"""Regression tests for the standard telemetry schedule."""

import unittest

from src.obd.sensors import SENSORS


class TestStandardSensorSchedule(unittest.TestCase):

    EXPECTED = {
        "engine_rpm": (0.5, 2.0),
        "vehicle_speed_mph": (0.5, 2.0),
        "throttle_position_pct": (2.0, 6.0),
        "engine_load_pct": (2.0, 6.0),
        "manifold_pressure_kpa": (2.0, 6.0),
        "ignition_timing_deg": (2.0, 6.0),
        "coolant_temp_f": (5.0, 15.0),
        "intake_temp_f": (5.0, 15.0),
        "battery_voltage": (5.0, 15.0),
    }

    def test_standard_sensor_schedule(self):

        self.assertEqual(
            set(SENSORS),
            set(self.EXPECTED),
        )

        for name, expected in self.EXPECTED.items():

            with self.subTest(sensor=name):

                config = SENSORS[name]

                self.assertEqual(
                    config.poll_interval,
                    expected[0],
                )

                self.assertEqual(
                    config.stale_after,
                    expected[1],
                )

    def test_stale_threshold_exceeds_interval(self):

        for name, config in SENSORS.items():

            with self.subTest(sensor=name):

                self.assertGreater(
                    config.stale_after,
                    config.poll_interval,
                )

    def test_standard_nominal_request_rate(self):

        rate = sum(
            1.0 / config.poll_interval
            for config in SENSORS.values()
        )

        self.assertAlmostEqual(rate, 6.6)


if __name__ == "__main__":
    unittest.main()
