"""Vehicle-level ECU connectivity integration tests."""

import unittest

from types import SimpleNamespace
from unittest.mock import patch

import obd

from obd.OBDResponse import OBDResponse

from src.obd.vehicle import OBDVehicle


class TestVehicleConnectivity(unittest.TestCase):

    def setUp(self):
        self.vehicle = OBDVehicle(
            port="/dev/test-obd"
        )

        self.addCleanup(self.vehicle.disconnect)

        self.resolve = self.start_patch(
            "src.obd.vehicle.resolve_port"
        )

        self.resolve.return_value = "/dev/test-obd"

        self.obd = self.start_patch(
            "src.obd.vehicle.obd.OBD"
        )

        self.start = self.start_patch(
            "src.obd.poller.SensorPoller.start"
        )

        self.connection = self.obd.return_value

        self.connection.status.return_value = (
            obd.OBDStatus.CAR_CONNECTED
        )

        self.connection.is_connected.return_value = True
        self.connection.supports.return_value = True

        self.connection.query.side_effect = (
            self.valid_response
        )

        self.connection.protocol_name.return_value = (
            "SAE J1850 VPW"
        )

    def start_patch(self, target):
        patcher = patch(target)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def valid_response(self, command):
        self.assertEqual(command.command, b"0100")

        message = SimpleNamespace(
            data=bytearray.fromhex(
                "41 00 BF BE B9 90"
            ),
            ecu=command.ecu,
        )

        return command([message])

    def null_response(self, command):
        return OBDResponse(command)

    def assert_rejected(self):
        self.assertFalse(self.vehicle.connect())
        self.assertFalse(self.vehicle.is_connected())
        self.assertIsNone(self.vehicle._connection)

        self.start.assert_not_called()
        self.connection.supports.assert_not_called()
        self.connection.close.assert_called_once()

    def test_adapter_not_connected(self):
        self.connection.status.return_value = (
            obd.OBDStatus.NOT_CONNECTED
        )

        self.assert_rejected()
        self.connection.query.assert_not_called()

    def test_adapter_only_connection(self):
        self.connection.status.return_value = (
            obd.OBDStatus.ELM_CONNECTED
        )

        self.assert_rejected()
        self.connection.query.assert_not_called()

    def test_obd_socket_only_connection(self):
        self.connection.status.return_value = (
            obd.OBDStatus.OBD_CONNECTED
        )

        self.assert_rejected()
        self.connection.query.assert_not_called()

    def test_false_car_connected_status(self):
        self.connection.query.side_effect = (
            self.null_response
        )

        self.assert_rejected()
        self.connection.query.assert_called_once()

    def test_malformed_pid_response(self):
        def malformed(command):
            message = SimpleNamespace(
                data=bytearray.fromhex(
                    "41 00 BE DF"
                ),
                ecu=command.ecu,
            )

            return command([message])

        self.connection.query.side_effect = malformed

        self.assert_rejected()

    def test_verification_exception(self):
        self.connection.query.side_effect = (
            RuntimeError("Simulated serial failure")
        )

        self.assert_rejected()

    def test_disconnect_during_verification(self):
        def interrupted(command):
            response = self.valid_response(command)

            self.connection.status.return_value = (
                obd.OBDStatus.NOT_CONNECTED
            )

            return response

        self.connection.query.side_effect = interrupted

        self.assert_rejected()

    def test_verified_connection(self):
        self.assertTrue(self.vehicle.connect())
        self.assertTrue(self.vehicle.is_connected())

        self.connection.query.assert_called_once()
        self.start.assert_called_once()

        self.assertEqual(
            self.connection.supports.call_count,
            9,
        )

        self.connection.close.assert_not_called()

    def test_verification_precedes_discovery(self):
        events = []

        def query(command):
            events.append("verify")
            return self.valid_response(command)

        def supports(command):
            events.append("discover")
            return True

        def start():
            events.append("poll")

        self.connection.query.side_effect = query
        self.connection.supports.side_effect = supports
        self.start.side_effect = start

        self.assertTrue(self.vehicle.connect())

        self.assertEqual(
            events,
            ["verify"] + ["discover"] * 9 + ["poll"],
        )

    def test_recovery_after_failed_verification(self):
        self.connection.query.side_effect = (
            self.null_response
        )

        self.assertFalse(self.vehicle.connect())
        self.start.assert_not_called()

        self.connection.query.side_effect = (
            self.valid_response
        )

        self.assertTrue(self.vehicle.connect())
        self.assertTrue(self.vehicle.is_connected())

        self.assertEqual(self.obd.call_count, 2)
        self.assertEqual(
            self.connection.query.call_count,
            2,
        )

        self.connection.close.assert_called_once()
        self.start.assert_called_once()


if __name__ == "__main__":
    unittest.main()
