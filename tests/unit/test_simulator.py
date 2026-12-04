"""Automated tests for the JeepOS telemetry simulator."""

import math
import unittest

from unittest.mock import patch

from src.obd.simulator import SimulatedVehicle
from src.obd.sensors import SENSORS


class TestSimulatedVehicle(unittest.TestCase):

    def setUp(self):
        self.vehicle = SimulatedVehicle()
        self.addCleanup(self.vehicle.disconnect)

    def test_initially_disconnected(self):
        self.assertFalse(self.vehicle.is_connected())

    def test_connect(self):
        self.assertTrue(self.vehicle.connect())
        self.assertTrue(self.vehicle.is_connected())

    def test_disconnect(self):
        self.vehicle.connect()
        self.vehicle.disconnect()

        self.assertFalse(self.vehicle.is_connected())

    def test_disconnected_telemetry(self):
        telemetry = self.vehicle.read()

        for name in SENSORS:
            with self.subTest(sensor=name):
                self.assertIsNone(
                    getattr(telemetry, name)
                )

    def test_all_running_sensors_available(self):
        self.vehicle.connect()
        telemetry = self.vehicle.read()

        for name in SENSORS:
            with self.subTest(sensor=name):
                value = getattr(telemetry, name)

                self.assertIsNotNone(value)
                self.assertTrue(math.isfinite(value))

    def test_all_engine_off_sensors_available(self):
        self.vehicle.engine_running = False
        self.vehicle.connect()
        telemetry = self.vehicle.read()

        for name in SENSORS:
            with self.subTest(sensor=name):
                self.assertIsNotNone(
                    getattr(telemetry, name)
                )

    def test_engine_off_values(self):
        self.vehicle.engine_running = False
        self.vehicle.connect()
        telemetry = self.vehicle.read()

        self.assertEqual(telemetry.engine_rpm, 0)
        self.assertEqual(telemetry.vehicle_speed_mph, 0)
        self.assertEqual(telemetry.engine_load_pct, 0)
        self.assertEqual(telemetry.ignition_timing_deg, 0)
        self.assertEqual(telemetry.manifold_pressure_kpa, 94)
        self.assertEqual(telemetry.throttle_position_pct, 11.76)
        self.assertEqual(telemetry.battery_voltage, 12.5)

    def test_running_engine_values(self):
        self.vehicle.connect()
        telemetry = self.vehicle.read()

        self.assertGreater(telemetry.engine_rpm, 0)
        self.assertGreater(telemetry.battery_voltage, 13)
        self.assertGreater(telemetry.manifold_pressure_kpa, 0)
        self.assertLessEqual(telemetry.manifold_pressure_kpa, 94)

    def test_fresh_telemetry(self):
        self.vehicle.connect()

        self.assertFalse(self.vehicle.read().is_stale())

    def test_coolant_warmup(self):
        self.vehicle.connect()

        with patch(
            "src.obd.simulator.time.monotonic",
            return_value=self.vehicle.start_time + 100,
        ):
            telemetry = self.vehicle.read()

        self.assertEqual(telemetry.coolant_temp_f, 120)

    def test_coolant_temperature_limit(self):
        self.vehicle.connect()

        with patch(
            "src.obd.simulator.time.monotonic",
            return_value=self.vehicle.start_time + 1000,
        ):
            telemetry = self.vehicle.read()

        self.assertEqual(telemetry.coolant_temp_f, 195)

    def test_sensor_ranges_over_time(self):
        self.vehicle.connect()

        for elapsed in range(0, 600, 5):
            with self.subTest(elapsed=elapsed):

                with patch(
                    "src.obd.simulator.time.monotonic",
                    return_value=self.vehicle.start_time + elapsed,
                ):
                    telemetry = self.vehicle.read()

                self.assertGreaterEqual(
                    telemetry.engine_rpm, 0
                )

                self.assertGreaterEqual(
                    telemetry.vehicle_speed_mph, 0
                )

                self.assertTrue(
                    0 <= telemetry.throttle_position_pct <= 100
                )

                self.assertTrue(
                    0 <= telemetry.engine_load_pct <= 100
                )

                self.assertTrue(
                    30 <= telemetry.manifold_pressure_kpa <= 94
                )

                self.assertTrue(
                    4 <= telemetry.ignition_timing_deg <= 20
                )

                self.assertTrue(
                    14.1 <= telemetry.battery_voltage <= 14.3
                )

    def test_reconnect_resets_simulation(self):
        self.vehicle.connect()
        self.vehicle.disconnect()

        with patch(
            "src.obd.simulator.time.monotonic",
            return_value=1000,
        ):
            self.vehicle.connect()

            self.assertEqual(self.vehicle.start_time, 1000)

            telemetry = self.vehicle.read()

        self.assertEqual(telemetry.coolant_temp_f, 70)

    def test_serialization(self):
        self.vehicle.connect()
        result = self.vehicle.read().as_dict()

        for name in SENSORS:
            with self.subTest(sensor=name):
                self.assertIn(name, result)
                self.assertIsNotNone(result[name])


if __name__ == "__main__":
    unittest.main()
