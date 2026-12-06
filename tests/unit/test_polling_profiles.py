"""Tests for profile-specific telemetry configuration."""

import unittest

from unittest.mock import MagicMock, patch

import obd

from src.obd.cache import TelemetryCache
from src.obd.poller import SensorPoller
from src.obd.profiles import (
    FUEL_TRIM_SENSORS,
    get_polling_profile,
    nominal_request_rate,
)
from src.obd.sensors import SENSORS
from src.obd.telemetry import SensorStatus
from src.obd.vehicle import OBDVehicle
from src.main import parse_arguments, create_vehicle


class TestPollingProfiles(unittest.TestCase):

    def test_standard_profile_unchanged(self):
        profile = get_polling_profile("standard")

        self.assertEqual(dict(profile), SENSORS)
        self.assertEqual(len(profile), 9)
        self.assertAlmostEqual(
            nominal_request_rate("standard"),
            6.6,
        )

    def test_diagnostics_profile(self):
        profile = get_polling_profile("diagnostics")

        self.assertEqual(len(profile), 15)

        for name, config in SENSORS.items():
            self.assertEqual(profile[name], config)

        for name, config in FUEL_TRIM_SENSORS.items():
            self.assertEqual(profile[name], config)
            self.assertEqual(config.poll_interval, 10.0)
            self.assertEqual(config.stale_after, 30.0)

        self.assertAlmostEqual(
            nominal_request_rate("diagnostics"),
            7.2,
        )

    def test_unknown_profile(self):
        with self.assertRaises(ValueError):
            get_polling_profile("invalid")

    def test_profile_is_immutable(self):
        profile = get_polling_profile()

        with self.assertRaises(TypeError):
            profile["invalid"] = None

    def test_standard_cache(self):
        cache = TelemetryCache()

        self.assertEqual(
            cache.statistics()["configured_sensors"],
            9,
        )

    def test_diagnostics_cache(self):
        cache = TelemetryCache(
            get_polling_profile("diagnostics")
        )

        self.assertEqual(
            cache.statistics()["configured_sensors"],
            15,
        )

        cache.update("short_fuel_trim_1_pct", -3.125)

        snapshot = cache.snapshot()

        self.assertEqual(
            snapshot.sensors[
                "short_fuel_trim_1_pct"
            ].value,
            -3.125,
        )

        self.assertEqual(
            cache.get_status("short_fuel_trim_1_pct"),
            SensorStatus.FRESH,
        )

        self.assertEqual(
            snapshot.as_dict()["sensors"][
                "short_fuel_trim_1_pct"
            ]["value"],
            -3.125,
        )

    def test_diagnostic_recovery_invalidation(self):
        cache = TelemetryCache(
            get_polling_profile("diagnostics")
        )

        cache.update("battery_voltage", 12.5)
        cache.update("long_fuel_trim_1_pct", 7.8125)

        cache.reset_for_recovery()

        self.assertEqual(
            cache.get_status("long_fuel_trim_1_pct"),
            SensorStatus.UNAVAILABLE,
        )

        self.assertEqual(
            cache.get_sensor(
                "long_fuel_trim_1_pct"
            ).successful_requests,
            1,
        )

        self.assertEqual(
            cache.get_sensor("battery_voltage").value,
            12.5,
        )

    def test_unsupported_diagnostic_sensor(self):
        cache = TelemetryCache(
            get_polling_profile("diagnostics")
        )

        name = "short_fuel_trim_2_pct"

        cache.set_supported(name, False)
        cache.update(name, 10.0)

        self.assertEqual(
            cache.get_status(name),
            SensorStatus.UNSUPPORTED,
        )

    def test_profile_specific_poller_selection(self):
        profile = get_polling_profile("diagnostics")

        cache = TelemetryCache(profile)
        poller = SensorPoller(cache, lambda name: 0.0)

        self.assertEqual(
            poller.enabled_sensors(),
            frozenset(profile),
        )

        poller.set_enabled_sensors({"battery_voltage"})

        self.assertEqual(
            poller.enabled_sensors(),
            frozenset({"battery_voltage"}),
        )

        poller.enable_all_sensors()

        self.assertEqual(
            poller.enabled_sensors(),
            frozenset(profile),
        )

    def test_standard_rejects_diagnostic_selection(self):
        poller = SensorPoller(
            TelemetryCache(),
            lambda name: 0.0,
        )

        with self.assertRaises(ValueError):
            poller.set_enabled_sensors(
                {"short_fuel_trim_1_pct"}
            )

    def test_independent_vehicle_profiles(self):
        standard = OBDVehicle()
        diagnostics = OBDVehicle(
            polling_profile="diagnostics"
        )

        self.assertEqual(len(standard.configs), 9)
        self.assertEqual(len(diagnostics.configs), 15)
        self.assertEqual(len(SENSORS), 9)

    def test_physical_fuel_trim_conversion(self):
        vehicle = OBDVehicle(
            polling_profile="diagnostics"
        )

        connection = MagicMock()
        connection.is_connected.return_value = True

        response = MagicMock()
        response.is_null.return_value = False
        response.value = obd.Unit.Quantity(
            -3.125,
            "percent",
        )

        connection.query.return_value = response

        vehicle._connection = connection
        vehicle._ecu_verified = True

        for name, config in FUEL_TRIM_SENSORS.items():
            self.assertAlmostEqual(
                vehicle._read_sensor(name),
                -3.125,
            )

            connection.query.assert_called_with(
                obd.commands[config.command]
            )

    def test_diagnostic_failure_not_ecu_failure(self):
        vehicle = OBDVehicle(
            polling_profile="diagnostics"
        )

        connection = MagicMock()
        connection.is_connected.return_value = True

        response = MagicMock()
        response.is_null.return_value = True

        connection.query.return_value = response

        vehicle._connection = connection
        vehicle._ecu_verified = True

        with patch.object(
            vehicle.health,
            "record_failure",
        ) as failure:

            self.assertIsNone(
                vehicle._read_sensor(
                    "short_fuel_trim_1_pct"
                )
            )

            failure.assert_not_called()

    def test_cli_default(self):
        with patch("sys.argv", ["JeepOS"]):
            args = parse_arguments()

        self.assertEqual(
            args.polling_profile,
            "standard",
        )

    def test_cli_diagnostics(self):
        with patch(
            "sys.argv",
            [
                "JeepOS",
                "--source", "obd",
                "--polling-profile", "diagnostics",
            ],
        ):
            args = parse_arguments()

        supervisor = create_vehicle(args)

        self.assertEqual(
            supervisor.vehicle.polling_profile,
            "diagnostics",
        )

        self.assertEqual(
            len(supervisor.vehicle.configs),
            15,
        )


if __name__ == "__main__":
    unittest.main()
