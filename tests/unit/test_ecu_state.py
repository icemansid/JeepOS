"""Tests for independent verified ECU connection state."""

import unittest

from unittest.mock import MagicMock

import obd

from src.obd.vehicle import OBDVehicle


class TestECUState(unittest.TestCase):

    def setUp(self):
        self.vehicle = OBDVehicle()

        self.connection = MagicMock()

        self.connection.status.return_value = (
            obd.OBDStatus.CAR_CONNECTED
        )

        self.connection.is_connected.return_value = True

        self.addCleanup(self.vehicle.disconnect)

    def test_initial_state(self):
        self.assertFalse(self.vehicle._ecu_verified)
        self.assertFalse(self.vehicle.is_connected())
        self.assertFalse(
            self.vehicle.is_adapter_connected()
        )

    def test_false_car_connected_status(self):
        self.vehicle._connection = self.connection

        self.assertTrue(
            self.vehicle.is_adapter_connected()
        )

        self.assertFalse(
            self.vehicle.is_connected()
        )

    def test_verified_connection(self):
        self.vehicle._connection = self.connection
        self.vehicle._ecu_verified = True

        self.assertTrue(
            self.vehicle.is_connected()
        )

    def test_verified_flag_without_connection(self):
        self.vehicle._ecu_verified = True

        self.assertFalse(
            self.vehicle.is_connected()
        )

    def test_library_connection_loss(self):
        self.vehicle._connection = self.connection
        self.vehicle._ecu_verified = True

        self.connection.is_connected.return_value = False

        self.assertFalse(
            self.vehicle.is_connected()
        )

    def test_disconnect_clears_verification(self):
        self.vehicle._connection = self.connection
        self.vehicle._ecu_verified = True

        self.vehicle.disconnect()

        self.assertFalse(self.vehicle._ecu_verified)
        self.assertFalse(self.vehicle.is_connected())
        self.assertFalse(
            self.vehicle.is_adapter_connected()
        )

        self.assertIsNone(
            self.vehicle._connection
        )

        self.connection.close.assert_called_once()

    def test_disconnect_without_connection(self):
        self.vehicle._ecu_verified = True

        self.vehicle.disconnect()

        self.assertFalse(
            self.vehicle._ecu_verified
        )

    def test_new_connection_requires_verification(self):
        self.vehicle._connection = self.connection
        self.vehicle._ecu_verified = True

        self.vehicle.disconnect()

        replacement = MagicMock()

        replacement.status.return_value = (
            obd.OBDStatus.CAR_CONNECTED
        )

        replacement.is_connected.return_value = True

        self.vehicle._connection = replacement

        self.assertTrue(
            self.vehicle.is_adapter_connected()
        )

        self.assertFalse(
            self.vehicle.is_connected()
        )

    def test_unverified_ecu_request_blocked(self):
        self.vehicle._connection = self.connection

        self.assertIsNone(
            self.vehicle._read_sensor("engine_rpm")
        )

        self.connection.query.assert_not_called()

    def test_unverified_adapter_voltage_allowed(self):
        self.vehicle._connection = self.connection

        response = MagicMock()

        response.is_null.return_value = False

        response.value = obd.Unit.Quantity(
            12.5,
            "volt",
        )

        self.connection.query.return_value = response

        self.assertFalse(
            self.vehicle.is_connected()
        )

        self.assertEqual(
            self.vehicle._read_sensor(
                "battery_voltage"
            ),
            12.5,
        )

        self.connection.query.assert_called_once_with(
            obd.commands.ELM_VOLTAGE
        )

    def test_close_exception_clears_verification(self):
        self.vehicle._connection = self.connection
        self.vehicle._ecu_verified = True

        self.connection.close.side_effect = (
            RuntimeError("Simulated close failure")
        )

        with self.assertRaises(RuntimeError):
            self.vehicle.disconnect()

        self.assertFalse(
            self.vehicle._ecu_verified
        )

        self.assertIsNone(
            self.vehicle._connection
        )

        self.assertFalse(
            self.vehicle.is_connected()
        )


if __name__ == "__main__":
    unittest.main()
