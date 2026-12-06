"""Offline diagnostics and capacity validation."""

import json
import unittest

from dataclasses import replace
from unittest.mock import patch

from src.main import parse_arguments, create_vehicle
from src.obd.diagnostics import (
    ECUStatus,
    FuelSystemStatus,
)
from src.obd.mock_reader import MockSensorReader
from src.obd.mock_vehicle import MockVehicle
from src.obd.profiles import (
    get_polling_profile,
    estimated_utilization,
    validate_polling_capacity,
    MAX_ESTIMATED_UTILIZATION,
)
from src.obd.simulator import SimulatedVehicle
from src.obd.telemetry import SensorStatus


class TestDiagnosticSimulation(unittest.TestCase):

    def test_standard_simulator_unchanged(self):
        vehicle = SimulatedVehicle()
        vehicle.connect()

        try:
            self.assertEqual(vehicle.read().sensors, {})
        finally:
            vehicle.disconnect()

    def test_diagnostic_simulator(self):
        vehicle = SimulatedVehicle(
            polling_profile="diagnostics"
        )

        vehicle.connect()

        try:
            snapshot = vehicle.read()

            self.assertEqual(len(snapshot.sensors), 6)

            self.assertIsInstance(
                snapshot.sensors["ecu_status"].value,
                ECUStatus,
            )

            self.assertIsInstance(
                snapshot.sensors["fuel_system_status"].value,
                FuelSystemStatus,
            )

            self.assertIsNotNone(snapshot.engine_rpm)

            json.dumps(snapshot.as_dict())

        finally:
            vehicle.disconnect()

    def test_engine_off_diagnostics(self):
        vehicle = SimulatedVehicle(
            engine_running=False,
            polling_profile="diagnostics",
        )

        vehicle.connect()

        try:
            snapshot = vehicle.read()

            self.assertEqual(snapshot.engine_rpm, 0)

            self.assertEqual(
                snapshot.sensors[
                    "fuel_system_status"
                ].status(),
                SensorStatus.UNAVAILABLE,
            )

            self.assertEqual(
                snapshot.sensors[
                    "short_fuel_trim_1_pct"
                ].value,
                0.0,
            )

        finally:
            vehicle.disconnect()

    def test_mock_reader_structured_values(self):
        reader = MockSensorReader(
            simulate_latency=False
        )

        self.assertIsInstance(
            reader("ecu_status"),
            ECUStatus,
        )

        self.assertIsInstance(
            reader("fuel_system_status"),
            FuelSystemStatus,
        )

        self.assertIsInstance(
            reader("short_fuel_trim_1_pct"),
            float,
        )

    def test_mock_reader_failure(self):
        reader = MockSensorReader(
            failure_rate=1.0,
            simulate_latency=False,
        )

        self.assertIsNone(reader("ecu_status"))
        self.assertIsNone(reader("fuel_system_status"))

    def test_mock_vehicle_profile(self):
        vehicle = MockVehicle(
            polling_profile="diagnostics",
            simulate_latency=False,
        )

        self.assertEqual(
            vehicle.cache.statistics()["configured_sensors"],
            15,
        )

        self.assertEqual(
            len(vehicle.poller.enabled_sensors()),
            15,
        )

    def test_mock_diagnostic_failure_isolation(self):
        vehicle = MockVehicle(
            polling_profile="diagnostics",
            failure_rate=1.0,
            simulate_latency=False,
        )

        with patch.object(
            vehicle.health,
            "record_failure",
        ) as failure:

            self.assertIsNone(
                vehicle._read_sensor("ecu_status")
            )

            failure.assert_not_called()

    def test_cli_simulator_profile(self):
        with patch(
            "sys.argv",
            [
                "JeepOS",
                "--source", "simulator",
                "--polling-profile", "diagnostics",
            ],
        ):
            args = parse_arguments()

        vehicle = create_vehicle(args)

        self.assertEqual(
            vehicle.polling_profile,
            "diagnostics",
        )

    def test_cli_mock_profile(self):
        with patch(
            "sys.argv",
            [
                "JeepOS",
                "--source", "mock",
                "--polling-profile", "diagnostics",
            ],
        ):
            args = parse_arguments()

        vehicle = create_vehicle(args)

        self.assertEqual(
            vehicle.polling_profile,
            "diagnostics",
        )


class TestPollingCapacity(unittest.TestCase):

    def test_profiles_under_limit(self):
        for name in ("standard", "diagnostics"):

            profile = get_polling_profile(name)

            self.assertLess(
                validate_polling_capacity(profile),
                MAX_ESTIMATED_UTILIZATION,
            )

    def test_diagnostic_utilization(self):
        standard = estimated_utilization(
            get_polling_profile("standard")
        )

        diagnostics = estimated_utilization(
            get_polling_profile("diagnostics")
        )

        self.assertAlmostEqual(
            diagnostics - standard,
            0.06,
        )

    def test_excessive_polling_rejected(self):
        profile = dict(
            get_polling_profile("diagnostics")
        )

        original = profile["engine_rpm"]

        profile["engine_rpm"] = replace(
            original,
            poll_interval=0.1,
        )

        with self.assertRaises(ValueError):
            validate_polling_capacity(profile)

    def test_zero_interval_rejected(self):
        profile = dict(
            get_polling_profile("standard")
        )

        profile["engine_rpm"] = replace(
            profile["engine_rpm"],
            poll_interval=0.0,
        )

        with self.assertRaises(ValueError):
            validate_polling_capacity(profile)

    def test_invalid_freshness_threshold_rejected(self):
        profile = dict(
            get_polling_profile("standard")
        )

        profile["battery_voltage"] = replace(
            profile["battery_voltage"],
            stale_after=1.0,
        )

        with self.assertRaises(ValueError):
            validate_polling_capacity(profile)


if __name__ == "__main__":
    unittest.main()
