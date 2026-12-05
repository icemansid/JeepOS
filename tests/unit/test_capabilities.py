"""Tests for independently verified sensor capabilities."""

import unittest

from unittest.mock import MagicMock

import obd

from obd.decoders import BitArray

from src.obd.capabilities import (
    discover_sensor_capabilities,
)
from src.obd.sensors import SENSORS
from src.obd.vehicle import OBDVehicle


def bitmap_from_hex(value):
    return BitArray(
        bytearray.fromhex(value)
    )


class TestSensorCapabilities(unittest.TestCase):

    def setUp(self):
        self.connection = MagicMock()

        self.connection.supported_commands = {
            obd.commands.ELM_VOLTAGE
        }

        self.connection.supports.side_effect = (
            lambda command:
            command in self.connection.supported_commands
        )

        self.bitmap = bitmap_from_hex(
            "BF BE B9 90"
        )

    def discover(self, bitmap=None):
        if bitmap is None:
            bitmap = self.bitmap

        return discover_sensor_capabilities(
            self.connection,
            bitmap,
        )

    def test_physical_jeep_bitmap(self):
        capabilities = self.discover()

        self.assertEqual(
            set(capabilities),
            set(SENSORS),
        )

        self.assertTrue(
            all(capabilities.values())
        )

    def test_missing_library_capabilities_restored(self):
        self.assertFalse(
            self.connection.supports(
                obd.commands.RPM
            )
        )

        capabilities = self.discover()

        self.assertTrue(
            capabilities["engine_rpm"]
        )

        self.assertTrue(
            self.connection.supports(
                obd.commands.RPM
            )
        )

    def test_all_verified_commands_available(self):
        self.discover()

        for config in SENSORS.values():
            with self.subTest(sensor=config.name):
                self.assertIn(
                    obd.commands[config.command],
                    self.connection.supported_commands,
                )

    def test_unsupported_sensor_excluded(self):
        capabilities = self.discover(
            bitmap_from_hex("BF BC B9 90")
        )

        self.assertFalse(
            capabilities["intake_temp_f"]
        )

        self.assertTrue(
            capabilities["coolant_temp_f"]
        )

    def test_incorrect_library_capability_removed(self):
        self.connection.supported_commands.add(
            obd.commands.INTAKE_TEMP
        )

        capabilities = self.discover(
            bitmap_from_hex("BF BC B9 90")
        )

        self.assertFalse(
            capabilities["intake_temp_f"]
        )

        self.assertNotIn(
            obd.commands.INTAKE_TEMP,
            self.connection.supported_commands,
        )

    def test_battery_independent_of_bitmap(self):
        capabilities = self.discover(
            bitmap_from_hex("00 10 00 00")
        )

        self.assertTrue(
            capabilities["battery_voltage"]
        )

    def test_missing_voltage_command_restored(self):
        self.connection.supported_commands.clear()

        self.discover()

        self.assertIn(
            obd.commands.ELM_VOLTAGE,
            self.connection.supported_commands,
        )

    def test_no_additional_diagnostic_requests(self):
        self.discover()

        self.connection.query.assert_not_called()

    def test_invalid_bitmap_type(self):
        with self.assertRaises(ValueError):
            self.discover("invalid")

    def test_short_bitmap_rejected(self):
        with self.assertRaises(ValueError):
            self.discover(
                bitmap_from_hex("BF BE")
            )

    def test_long_bitmap_rejected(self):
        with self.assertRaises(ValueError):
            self.discover(
                bitmap_from_hex("BF BE B9 90 00")
            )

    def test_zero_bitmap_rejected(self):
        with self.assertRaises(ValueError):
            self.discover(
                bitmap_from_hex("00 00 00 00")
            )

    def test_rediscovery_updates_capabilities(self):
        self.discover()

        reduced = self.discover(
            bitmap_from_hex("BF BC B9 90")
        )

        self.assertFalse(
            reduced["intake_temp_f"]
        )

        restored = self.discover()

        self.assertTrue(
            restored["intake_temp_f"]
        )

    def test_unconfigured_commands_unchanged(self):
        self.connection.supported_commands.add(
            obd.commands.SHORT_FUEL_TRIM_1
        )

        self.discover()

        self.assertIn(
            obd.commands.SHORT_FUEL_TRIM_1,
            self.connection.supported_commands,
        )

    def test_bitmap_is_not_modified(self):
        original = str(self.bitmap)

        self.discover()

        self.assertEqual(
            str(self.bitmap),
            original,
        )


class TestUnsupportedSensorPolling(unittest.TestCase):

    def test_unsupported_request_blocked(self):
        vehicle = OBDVehicle()

        vehicle._connection = MagicMock()
        vehicle._ecu_verified = True

        vehicle._connection.is_connected.return_value = True

        vehicle.cache.set_supported(
            "intake_temp_f",
            False,
        )

        original = vehicle.health.statistics()

        self.assertIsNone(
            vehicle._read_sensor("intake_temp_f")
        )

        vehicle._connection.query.assert_not_called()

        current = vehicle.health.statistics()

        for key in (
            "successful_requests",
            "failed_requests",
        ):
            self.assertEqual(
                current[key],
                original[key],
            )

        vehicle.disconnect()


if __name__ == "__main__":
    unittest.main()
