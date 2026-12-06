"""Tests for adapter-only connection retention."""

import time
import unittest

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import obd

from obd.OBDResponse import OBDResponse

from src.obd.sensors import SENSORS
from src.obd.vehicle import OBDVehicle


class TestAdapterLifecycle(unittest.TestCase):

    def setUp(self):
        self.vehicle = OBDVehicle(
            port="/dev/test-obd"
        )

        self.resolve = self.start_patch(
            "src.obd.vehicle.resolve_port"
        )

        self.resolve.return_value = "/dev/test-obd"

        self.constructor = self.start_patch(
            "src.obd.vehicle.obd.OBD"
        )

        self.connection = self.constructor.return_value

        self.connection.status.return_value = (
            obd.OBDStatus.ELM_CONNECTED
        )

        self.connection.is_connected.return_value = False
        self.connection.supports.return_value = True

        self.connection.query.side_effect = (
            self.null_response
        )

        self.addCleanup(self.vehicle.disconnect)

    def start_patch(self, target):
        patcher = patch(target)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def null_response(self, command):
        return OBDResponse(command)

    def valid_response(self, command):
        if command.command == b"0100":
            message = SimpleNamespace(
                data=bytearray.fromhex(
                    "41 00 BF BE B9 90"
                ),
                ecu=command.ecu,
            )

            return command([message])

        if command.command == b"ATRV":
            response = MagicMock()
            response.is_null.return_value = False
            response.value = obd.Unit.Quantity(
                12.5,
                "volt",
            )

            return response

        return OBDResponse(command)

    def wait_until(self, condition, timeout=3.0):
        deadline = time.monotonic() + timeout

        while time.monotonic() < deadline:
            if condition():
                return True

            time.sleep(0.01)

        return condition()

    def assert_adapter_only(self):
        self.assertTrue(
            self.vehicle.is_adapter_connected()
        )

        self.assertFalse(
            self.vehicle.is_connected()
        )

        self.assertFalse(
            self.vehicle._ecu_verified
        )

        self.assertEqual(
            self.vehicle.poller.enabled_sensors(),
            frozenset({"battery_voltage"}),
        )

        self.connection.close.assert_not_called()
        self.connection.supports.assert_not_called()

    def test_elm_connected_retained(self):
        with patch.object(
            self.vehicle.poller, "start"
        ) as start:
            self.assertTrue(
                self.vehicle.connect_adapter()
            )

            self.assert_adapter_only()
            start.assert_called_once()

        self.connection.query.assert_not_called()

    def test_obd_connected_retained(self):
        self.connection.status.return_value = (
            obd.OBDStatus.OBD_CONNECTED
        )

        with patch.object(
            self.vehicle.poller, "start"
        ):
            self.assertTrue(
                self.vehicle.connect_adapter()
            )

            self.assert_adapter_only()

        self.connection.query.assert_not_called()

    def test_false_car_connected_retained(self):
        self.connection.status.return_value = (
            obd.OBDStatus.CAR_CONNECTED
        )

        self.connection.is_connected.return_value = True

        with patch.object(
            self.vehicle.poller, "start"
        ):
            self.assertTrue(
                self.vehicle.connect_adapter()
            )

            self.assert_adapter_only()

        self.connection.query.assert_called_once()

    def test_disconnected_adapter_rejected(self):
        self.connection.status.return_value = (
            obd.OBDStatus.NOT_CONNECTED
        )

        with patch.object(
            self.vehicle.poller, "start"
        ) as start:
            self.assertFalse(
                self.vehicle.connect_adapter()
            )

            start.assert_not_called()

        self.assertIsNone(
            self.vehicle._connection
        )

        self.connection.close.assert_called_once()

    def test_adapter_lost_during_verification(self):
        self.connection.status.return_value = (
            obd.OBDStatus.CAR_CONNECTED
        )

        def interrupted(command):
            self.connection.status.return_value = (
                obd.OBDStatus.NOT_CONNECTED
            )

            return self.null_response(command)

        self.connection.query.side_effect = interrupted

        with patch.object(
            self.vehicle.poller, "start"
        ) as start:
            self.assertFalse(
                self.vehicle.connect_adapter()
            )

            start.assert_not_called()

        self.assertIsNone(
            self.vehicle._connection
        )

        self.connection.close.assert_called_once()

    def test_strict_connect_still_rejects_adapter_only(self):
        with patch.object(
            self.vehicle.poller, "start"
        ) as start:
            self.assertFalse(
                self.vehicle.connect()
            )

            start.assert_not_called()

        self.assertIsNone(
            self.vehicle._connection
        )

        self.connection.close.assert_called_once()

    def test_verified_ecu_enables_all_sensors(self):
        self.connection.status.return_value = (
            obd.OBDStatus.CAR_CONNECTED
        )

        self.connection.is_connected.return_value = True

        self.connection.query.side_effect = (
            self.valid_response
        )

        with patch.object(
            self.vehicle.poller, "start"
        ) as start:
            self.assertTrue(
                self.vehicle.connect_adapter()
            )

            start.assert_called_once()

        self.assertTrue(
            self.vehicle.is_connected()
        )

        self.assertTrue(
            self.vehicle.is_adapter_connected()
        )

        self.assertEqual(
            self.vehicle.poller.enabled_sensors(),
            frozenset(SENSORS),
        )

        self.assertEqual(
            self.connection.supports.call_count,
            len(SENSORS),
        )

    def test_existing_adapter_session_reused(self):
        self.connection.query.side_effect = (
            self.valid_response
        )

        self.assertTrue(
            self.vehicle.connect_adapter()
        )

        self.assertTrue(
            self.vehicle.poller.is_running()
        )

        self.assertTrue(
            self.vehicle.connect_adapter()
        )

        self.constructor.assert_called_once()
        self.connection.close.assert_not_called()

    def test_strict_connect_does_not_interrupt_adapter(self):
        self.connection.query.side_effect = (
            self.valid_response
        )

        self.assertTrue(
            self.vehicle.connect_adapter()
        )

        self.assertFalse(
            self.vehicle.connect()
        )

        self.assertTrue(
            self.vehicle.poller.is_running()
        )

        self.assert_adapter_only()

        self.constructor.assert_called_once()

    def test_existing_verified_connection_reused(self):
        self.connection.status.return_value = (
            obd.OBDStatus.CAR_CONNECTED
        )

        self.connection.is_connected.return_value = True

        self.connection.query.side_effect = (
            self.valid_response
        )

        with patch.object(
            self.vehicle.poller, "start"
        ) as start:
            self.assertTrue(
                self.vehicle.connect()
            )

            self.assertTrue(
                self.vehicle.connect_adapter()
            )

            start.assert_called_once()

        self.constructor.assert_called_once()
        self.connection.close.assert_not_called()

    def test_capabilities_preserved_in_adapter_only_mode(self):
        self.vehicle.cache.set_supported(
            "engine_rpm", False
        )

        self.vehicle.cache.set_supported(
            "battery_voltage", False
        )

        before = {
            name: self.vehicle.cache.get_sensor(
                name
            ).supported
            for name in SENSORS
            if name != "battery_voltage"
        }

        with patch.object(
            self.vehicle.poller, "start"
        ):
            self.assertTrue(
                self.vehicle.connect_adapter()
            )

        after = {
            name: self.vehicle.cache.get_sensor(
                name
            ).supported
            for name in SENSORS
            if name != "battery_voltage"
        }

        self.assertEqual(before, after)

        self.assertTrue(
            self.vehicle.cache.get_sensor(
                "battery_voltage"
            ).supported
        )

    def test_actual_background_voltage_polling(self):
        self.connection.query.side_effect = (
            self.valid_response
        )

        self.assertTrue(
            self.vehicle.connect_adapter()
        )

        self.assertTrue(
            self.wait_until(
                lambda: self.vehicle.cache.get_sensor(
                    "battery_voltage"
                ).successful_requests >= 2,
                timeout=12.0
            )
        )

        self.vehicle.disconnect()

        snapshot = self.vehicle.read()

        self.assertEqual(
            snapshot.battery_voltage,
            12.5,
        )

        for call in self.connection.query.call_args_list:
            command = call.args[0]

            self.assertEqual(
                command.command,
                b"ATRV",
            )

        for name in SENSORS:
            if name == "battery_voltage":
                continue

            sensor = self.vehicle.cache.get_sensor(name)

            self.assertEqual(
                sensor.successful_requests, 0
            )

            self.assertEqual(
                sensor.failed_requests, 0
            )

        health = self.vehicle.health.statistics()

        self.assertEqual(
            health["successful_requests"], 0
        )

        self.assertEqual(
            health["failed_requests"], 0
        )

        self.assertFalse(
            self.vehicle.poller.is_running()
        )

        self.connection.close.assert_called_once()

    def test_adapter_only_disconnect(self):
        self.connection.query.side_effect = (
            self.valid_response
        )

        self.assertTrue(
            self.vehicle.connect_adapter()
        )

        self.vehicle.disconnect()

        self.assertFalse(
            self.vehicle.is_adapter_connected()
        )

        self.assertFalse(
            self.vehicle.is_connected()
        )

        self.assertFalse(
            self.vehicle.poller.is_running()
        )

        self.assertIsNone(
            self.vehicle._connection
        )

        self.connection.close.assert_called_once()

    def test_polling_start_failure_closes_adapter(self):
        with patch.object(
            self.vehicle.poller,
            "start",
            side_effect=RuntimeError(
                "Simulated polling startup failure"
            ),
        ):
            self.assertFalse(
                self.vehicle.connect_adapter()
            )

        self.assertIsNone(
            self.vehicle._connection
        )

        self.assertFalse(
            self.vehicle.is_adapter_connected()
        )

        self.assertFalse(
            self.vehicle.is_connected()
        )

        self.connection.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
