"""Tests for independent adapter and ECU verification."""

import unittest

from types import SimpleNamespace
from unittest.mock import MagicMock

import obd

from obd.decoders import BitArray
from obd.OBDResponse import OBDResponse

from src.obd.connectivity import (
    adapter_connected,
    verify_ecu,
)


class TestAdapterConnectivity(unittest.TestCase):

    def setUp(self):
        self.connection = MagicMock()

    def test_no_connection(self):
        self.assertFalse(adapter_connected(None))

    def test_not_connected(self):
        self.connection.status.return_value = (
            obd.OBDStatus.NOT_CONNECTED
        )

        self.assertFalse(
            adapter_connected(self.connection)
        )

    def test_elm_connected(self):
        self.connection.status.return_value = (
            obd.OBDStatus.ELM_CONNECTED
        )

        self.assertTrue(
            adapter_connected(self.connection)
        )

    def test_obd_connected(self):
        self.connection.status.return_value = (
            obd.OBDStatus.OBD_CONNECTED
        )

        self.assertTrue(
            adapter_connected(self.connection)
        )

    def test_car_connected(self):
        self.connection.status.return_value = (
            obd.OBDStatus.CAR_CONNECTED
        )

        self.assertTrue(
            adapter_connected(self.connection)
        )

    def test_unknown_status(self):
        self.connection.status.return_value = (
            "Unknown"
        )

        self.assertFalse(
            adapter_connected(self.connection)
        )

    def test_status_exception(self):
        self.connection.status.side_effect = (
            RuntimeError("Serial failure")
        )

        self.assertFalse(
            adapter_connected(self.connection)
        )


class TestECUVerification(unittest.TestCase):

    VALID_PAYLOAD = bytes.fromhex(
        "41 00 BE DF A9 00"
    )

    def setUp(self):
        self.connection = MagicMock()

        self.connection.status.return_value = (
            obd.OBDStatus.CAR_CONNECTED
        )

        self.connection.query.side_effect = (
            self.make_response
        )

    def make_response(self, command, payload=None):
        if payload is None:
            payload = self.VALID_PAYLOAD

        message = SimpleNamespace(
            data=bytearray(payload),
            ecu=command.ecu,
        )

        return command([message])

    def test_no_connection(self):
        self.assertIsNone(verify_ecu(None))

    def test_disconnected_adapter(self):
        self.connection.status.return_value = (
            obd.OBDStatus.NOT_CONNECTED
        )

        self.assertIsNone(
            verify_ecu(self.connection)
        )

        self.connection.query.assert_not_called()

    def test_adapter_only(self):
        self.connection.status.return_value = (
            obd.OBDStatus.ELM_CONNECTED
        )

        self.assertIsNone(
            verify_ecu(self.connection)
        )

        self.connection.query.assert_not_called()

    def test_obd_socket_only(self):
        self.connection.status.return_value = (
            obd.OBDStatus.OBD_CONNECTED
        )

        self.assertIsNone(
            verify_ecu(self.connection)
        )

        self.connection.query.assert_not_called()

    def test_valid_response(self):
        bitmap = verify_ecu(self.connection)

        self.assertIsInstance(bitmap, BitArray)
        self.assertEqual(len(bitmap), 32)

        self.assertEqual(
            str(bitmap),
            str(BitArray(self.VALID_PAYLOAD[2:])),
        )

    def test_zero_bitmap(self):
        self.connection.query.side_effect = (
            lambda command: self.make_response(
                command,
                bytes.fromhex("41 00 00 00 00 00"),
            )
        )

        bitmap = verify_ecu(self.connection)

        self.assertIsNotNone(bitmap)
        self.assertEqual(bitmap.num_set(), 0)

    def test_none_response(self):
        self.connection.query.side_effect = None
        self.connection.query.return_value = None

        self.assertIsNone(
            verify_ecu(self.connection)
        )

    def test_null_response(self):
        self.connection.query.side_effect = (
            lambda command: OBDResponse(command)
        )

        self.assertIsNone(
            verify_ecu(self.connection)
        )

    def test_wrong_response_mode(self):
        self.connection.query.side_effect = (
            lambda command: self.make_response(
                command,
                bytes.fromhex("42 00 BE DF A9 00"),
            )
        )

        self.assertIsNone(
            verify_ecu(self.connection)
        )

    def test_wrong_response_pid(self):
        self.connection.query.side_effect = (
            lambda command: self.make_response(
                command,
                bytes.fromhex("41 20 BE DF A9 00"),
            )
        )

        self.assertIsNone(
            verify_ecu(self.connection)
        )

    def test_short_response(self):
        self.connection.query.side_effect = (
            lambda command: self.make_response(
                command,
                bytes.fromhex("41 00 BE DF A9"),
            )
        )

        self.assertIsNone(
            verify_ecu(self.connection)
        )

    def test_long_response(self):
        self.connection.query.side_effect = (
            lambda command: self.make_response(
                command,
                bytes.fromhex(
                    "41 00 BE DF A9 00 FF"
                ),
            )
        )

        self.assertIsNone(
            verify_ecu(self.connection)
        )

    def test_invalid_bitmap_type(self):
        def response(command):
            result = self.make_response(command)
            result.value = "1" * 32
            return result

        self.connection.query.side_effect = response

        self.assertIsNone(
            verify_ecu(self.connection)
        )

    def test_inconsistent_bitmap(self):
        def response(command):
            result = self.make_response(command)
            result.value = BitArray(bytes(4))
            return result

        self.connection.query.side_effect = response

        self.assertIsNone(
            verify_ecu(self.connection)
        )

    def test_wrong_response_command(self):
        def response(command):
            result = self.make_response(command)
            result.command = obd.commands.RPM
            return result

        self.connection.query.side_effect = response

        self.assertIsNone(
            verify_ecu(self.connection)
        )

    def test_missing_messages(self):
        def response(command):
            result = self.make_response(command)
            result.messages = []
            return result

        self.connection.query.side_effect = response

        self.assertIsNone(
            verify_ecu(self.connection)
        )

    def test_query_exception(self):
        self.connection.query.side_effect = (
            RuntimeError("Serial failure")
        )

        self.assertIsNone(
            verify_ecu(self.connection)
        )

    def test_disconnect_during_query(self):
        def response(command):
            result = self.make_response(command)

            self.connection.status.return_value = (
                obd.OBDStatus.NOT_CONNECTED
            )

            return result

        self.connection.query.side_effect = response

        self.assertIsNone(
            verify_ecu(self.connection)
        )

    def test_original_command_unchanged(self):
        original = obd.commands.PIDS_A
        original_bytes = original.bytes

        self.assertIsNotNone(
            verify_ecu(self.connection)
        )

        self.connection.query.assert_called_once()

        queried = (
            self.connection.query.call_args.args[0]
        )

        self.assertIsNot(queried, original)
        self.assertEqual(queried.command, b"0100")
        self.assertEqual(queried.bytes, 0)
        self.assertEqual(original.bytes, original_bytes)
        self.assertEqual(original.bytes, 6)

    def test_status_exception(self):
        self.connection.status.side_effect = (
            RuntimeError("Status unavailable")
        )

        self.assertIsNone(
            verify_ecu(self.connection)
        )

        self.connection.query.assert_not_called()


if __name__ == "__main__":
    unittest.main()
