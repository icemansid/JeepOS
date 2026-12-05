"""Independent adapter voltage and connectivity tests."""

import unittest

from unittest.mock import MagicMock

import obd

from src.obd.vehicle import OBDVehicle


class TestAdapterVoltage(unittest.TestCase):

    def setUp(self):
        self.vehicle = OBDVehicle()

        self.connection = MagicMock()
        self.vehicle._connection = self.connection

        self.connection.status.return_value = (
            obd.OBDStatus.ELM_CONNECTED
        )

        self.connection.is_connected.return_value = False

        self.response = MagicMock()
        self.response.is_null.return_value = False

        self.response.value.to.return_value.magnitude = (
            12.5
        )

        self.connection.query.return_value = (
            self.response
        )

        self.addCleanup(self.vehicle.disconnect)

    def assert_ecu_health_unchanged(self, before):
        after = self.vehicle.health.statistics()

        for key in (
            "successful_requests",
            "failed_requests",
            "consecutive_failures",
        ):
            self.assertEqual(
                before[key],
                after[key],
            )

    def test_no_adapter(self):
        self.vehicle._connection = None

        self.assertFalse(
            self.vehicle.is_adapter_connected()
        )

        self.assertIsNone(
            self.vehicle._read_sensor(
                "battery_voltage"
            )
        )

        self.connection.query.assert_not_called()

    def test_disconnected_adapter(self):
        self.connection.status.return_value = (
            obd.OBDStatus.NOT_CONNECTED
        )

        self.assertFalse(
            self.vehicle.is_adapter_connected()
        )

        self.assertIsNone(
            self.vehicle._read_sensor(
                "battery_voltage"
            )
        )

        self.connection.query.assert_not_called()

    def test_elm_connected_voltage(self):
        self.assertTrue(
            self.vehicle.is_adapter_connected()
        )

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

    def test_obd_connected_voltage(self):
        self.connection.status.return_value = (
            obd.OBDStatus.OBD_CONNECTED
        )

        self.assertEqual(
            self.vehicle._read_sensor(
                "battery_voltage"
            ),
            12.5,
        )

    def test_car_connected_voltage(self):
        self.connection.status.return_value = (
            obd.OBDStatus.CAR_CONNECTED
        )

        self.connection.is_connected.return_value = True

        self.assertEqual(
            self.vehicle._read_sensor(
                "battery_voltage"
            ),
            12.5,
        )

    def test_unknown_adapter_status(self):
        self.connection.status.return_value = "Unknown"

        self.assertFalse(
            self.vehicle.is_adapter_connected()
        )

        self.assertIsNone(
            self.vehicle._read_sensor(
                "battery_voltage"
            )
        )

        self.connection.query.assert_not_called()

    def test_adapter_status_exception(self):
        self.connection.status.side_effect = (
            RuntimeError("Simulated status failure")
        )

        self.assertFalse(
            self.vehicle.is_adapter_connected()
        )

        self.assertIsNone(
            self.vehicle._read_sensor(
                "battery_voltage"
            )
        )

        self.connection.query.assert_not_called()

    def test_ecu_request_blocked(self):
        self.assertIsNone(
            self.vehicle._read_sensor("engine_rpm")
        )

        self.connection.query.assert_not_called()

    def test_voltage_success_excluded_from_ecu_health(self):
        before = self.vehicle.health.statistics()

        self.assertEqual(
            self.vehicle._read_sensor(
                "battery_voltage"
            ),
            12.5,
        )

        self.assert_ecu_health_unchanged(before)

    def test_null_voltage_response(self):
        before = self.vehicle.health.statistics()

        self.response.is_null.return_value = True

        self.assertIsNone(
            self.vehicle._read_sensor(
                "battery_voltage"
            )
        )

        self.assert_ecu_health_unchanged(before)

    def test_nonfinite_voltage_response(self):
        before = self.vehicle.health.statistics()

        for value in (
            float("nan"),
            float("inf"),
            float("-inf"),
        ):
            with self.subTest(value=value):
                self.response.value.to.return_value.magnitude = (
                    value
                )

                self.assertIsNone(
                    self.vehicle._read_sensor(
                        "battery_voltage"
                    )
                )

        self.assert_ecu_health_unchanged(before)

    def test_voltage_query_exception(self):
        before = self.vehicle.health.statistics()

        self.connection.query.side_effect = (
            RuntimeError("Simulated serial failure")
        )

        with self.assertRaises(RuntimeError):
            self.vehicle._read_sensor(
                "battery_voltage"
            )

        self.assert_ecu_health_unchanged(before)

    def test_voltage_conversion_exception(self):
        before = self.vehicle.health.statistics()

        self.response.value.to.side_effect = (
            ValueError("Simulated conversion failure")
        )

        with self.assertRaises(ValueError):
            self.vehicle._read_sensor(
                "battery_voltage"
            )

        self.assert_ecu_health_unchanged(before)

    def test_disconnected_voltage_excluded_from_ecu_health(self):
        before = self.vehicle.health.statistics()

        self.connection.status.return_value = (
            obd.OBDStatus.NOT_CONNECTED
        )

        self.assertIsNone(
            self.vehicle._read_sensor(
                "battery_voltage"
            )
        )

        self.assert_ecu_health_unchanged(before)


if __name__ == "__main__":
    unittest.main()
