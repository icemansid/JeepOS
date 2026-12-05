"""Integration tests for vehicle adapter selection."""

import unittest
from types import SimpleNamespace

import obd

from unittest.mock import patch

from src.obd.adapter import (
    AdapterNotFoundError,
    AmbiguousAdapterError,
)
from src.obd.health import ConnectionState
from src.obd.vehicle import OBDVehicle


def make_pid_response(command):
    """Return a decoded engine ECU capability response."""

    if command.command != b"0100":
        raise AssertionError(
            f"Unexpected discovery command: {command}"
        )

    message = SimpleNamespace(
        data=bytearray.fromhex("41 00 BF BE B9 90"),
        ecu=command.ecu,
    )

    return command([message])



class TestVehicleAdapterIntegration(unittest.TestCase):

    def setUp(self):
        self.vehicle = OBDVehicle()
        self.addCleanup(self.vehicle.disconnect)

        self.resolve = self.start_patch(
            "src.obd.vehicle.resolve_port"
        )

        self.obd = self.start_patch(
            "src.obd.vehicle.obd.OBD"
        )

        self.start = self.start_patch(
            "src.obd.poller.SensorPoller.start"
        )

        self.connection = self.obd.return_value

        self.connection.is_connected.return_value = True
        self.connection.status.return_value = (
            obd.OBDStatus.CAR_CONNECTED
        )
        self.connection.query.side_effect = (
            make_pid_response
        )
        self.connection.supports.return_value = True

        self.resolve.return_value = "/dev/ttyUSB0"

    def start_patch(self, target):
        patcher = patch(target)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def test_automatic_adapter_resolution(self):
        self.assertTrue(self.vehicle.connect())

        self.resolve.assert_called_once_with(None)

        self.assertEqual(
            self.obd.call_args.kwargs["portstr"],
            "/dev/ttyUSB0",
        )

    def test_explicit_port_forwarded(self):
        self.vehicle.port = "/dev/custom"
        self.resolve.return_value = "/dev/custom"

        self.assertTrue(self.vehicle.connect())

        self.resolve.assert_called_once_with("/dev/custom")

        self.assertEqual(
            self.obd.call_args.kwargs["portstr"],
            "/dev/custom",
        )

    def test_missing_adapter(self):
        self.resolve.side_effect = AdapterNotFoundError(
            "No adapter found"
        )

        self.assertFalse(self.vehicle.connect())
        self.assertFalse(self.vehicle.is_connected())

        self.obd.assert_not_called()
        self.start.assert_not_called()

    def test_ambiguous_adapters(self):
        self.resolve.side_effect = AmbiguousAdapterError(
            "Multiple adapters found"
        )

        self.assertFalse(self.vehicle.connect())

        self.obd.assert_not_called()
        self.start.assert_not_called()

    def test_adapter_available_on_retry(self):
        self.resolve.side_effect = [
            AdapterNotFoundError("No adapter found"),
            "/dev/ttyUSB0",
        ]

        self.assertFalse(self.vehicle.connect())
        self.assertTrue(self.vehicle.connect())

        self.assertEqual(self.resolve.call_count, 2)
        self.obd.assert_called_once()

    def test_adapter_path_changes_on_reconnect(self):
        self.resolve.side_effect = [
            "/dev/ttyUSB0",
            "/dev/ttyUSB1",
        ]

        self.assertTrue(self.vehicle.connect())
        self.vehicle.disconnect()
        self.assertTrue(self.vehicle.connect())

        paths = [
            call.kwargs["portstr"]
            for call in self.obd.call_args_list
        ]

        self.assertEqual(
            paths,
            ["/dev/ttyUSB0", "/dev/ttyUSB1"],
        )

    def test_serial_configuration_preserved(self):
        self.vehicle.baudrate = 38400
        self.vehicle.protocol = "2"
        self.vehicle.timeout = 3.0

        self.assertTrue(self.vehicle.connect())

        self.obd.assert_called_once_with(
            portstr="/dev/ttyUSB0",
            baudrate=38400,
            protocol="2",
            fast=False,
            timeout=3.0,
        )

    def test_health_reset_before_polling(self):
        def simulate_handshake(*args, **kwargs):
            for _ in range(10):
                self.vehicle.health.record_failure()

            self.assertTrue(
                self.vehicle.health.needs_reconnect()
            )

            return self.connection

        self.obd.side_effect = simulate_handshake

        def verify_health():
            self.assertEqual(
                self.vehicle.health.state(),
                ConnectionState.CONNECTING,
            )

            self.assertEqual(
                self.vehicle.health.statistics()[
                    "failed_requests"
                ],
                0,
            )

        self.start.side_effect = verify_health

        self.assertTrue(self.vehicle.connect())
        self.start.assert_called_once()


if __name__ == "__main__":
    unittest.main()
