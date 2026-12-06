"""Read-only freeze-frame retrieval and ownership tests."""

import unittest

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from obd.protocols import SAE_J1850_VPW

from src.obd.freeze_frame import SENSORS
from src.obd.freeze_frame_reader import (
    extract_payload,
    make_command,
    read_freeze_frame,
)
from src.obd.vehicle import OBDVehicle


TRIGGER = bytes.fromhex("42 02 00 01 71")
EMPTY = bytes.fromhex("42 02 00 00 00")


def frame(payload, transmitter=0x10):

    return SimpleNamespace(
        data=bytearray(payload),
        tx_id=transmitter,
    )


def response(payload, transmitter=0x10):

    frames = (
        []
        if payload is None
        else [frame(payload, transmitter)]
    )

    return SimpleNamespace(
        messages=[
            SimpleNamespace(frames=frames)
        ]
    )


def bitmap(pids):

    value = sum(
        1 << (32 - pid)
        for pid in pids
    )

    return (
        bytes.fromhex("42 00 00")
        + value.to_bytes(4, "big")
    )


class TestFreezeFrameCommands(unittest.TestCase):

    def test_explicit_frame_number(self):

        command = make_command(0x0C)

        self.assertEqual(
            command.command,
            b"020C00",
        )

        self.assertEqual(command.bytes, 0)
        self.assertFalse(command.fast)

    def test_command_allowlist(self):

        for pid in (0x00, 0x02, *SENSORS):

            command = make_command(pid)

            self.assertEqual(
                command.command,
                f"02{pid:02X}00".encode(),
            )

    def test_unknown_pid_rejected(self):

        with self.assertRaises(ValueError):
            make_command(0xFF)

    def test_actual_installed_parser(self):

        protocol = SAE_J1850_VPW([
            "48 6B 10 41 00 BF BE B9 90 00"
        ])

        command = make_command(0x02)

        messages = protocol([
            "48 6B 10 42 02 00 01 71 00"
        ])

        result = command(messages)

        ecu, payload = extract_payload(
            result,
            0x02,
        )

        self.assertEqual(ecu, 0x10)
        self.assertEqual(payload, TRIGGER)

    def test_conflicting_ecus_rejected(self):

        result = SimpleNamespace(
            messages=[
                SimpleNamespace(
                    frames=[
                        frame(TRIGGER, 0x10),
                        frame(TRIGGER, 0x18),
                    ]
                )
            ]
        )

        with self.assertRaises(ValueError):

            extract_payload(result, 0x02)

    def test_duplicate_identical_response(self):

        result = SimpleNamespace(
            messages=[
                SimpleNamespace(
                    frames=[
                        frame(TRIGGER),
                        frame(TRIGGER),
                    ]
                )
            ]
        )

        ecu, payload = extract_payload(
            result,
            0x02,
        )

        self.assertEqual(ecu, 0x10)
        self.assertEqual(payload, TRIGGER)

    def test_missing_transmitter_rejected(self):

        with self.assertRaises(ValueError):

            extract_payload(
                response(TRIGGER, None),
                0x02,
            )


class TestFreezeFrameRetrieval(unittest.TestCase):

    def setUp(self):

        self.connection = MagicMock()

        self.connection.protocol_id.return_value = "2"

        self.commands = []

        self.payloads = {
            b"020200": TRIGGER,
            b"020000": bitmap({0x02, 0x05, 0x0C}),
            b"020500": bytes.fromhex("42 05 00 82"),
            b"020C00": bytes.fromhex("42 0C 00 21 98"),
        }

        def query(command, force=False):

            self.assertTrue(force)
            self.commands.append(command.command)

            payload = self.payloads.get(
                command.command
            )

            return response(payload)

        self.connection.query.side_effect = query

        verification = patch(
            "src.obd.freeze_frame_reader.verify_ecu",
            return_value=object(),
        )

        self.verify = verification.start()

        self.addCleanup(verification.stop)

    def test_complete_scan(self):

        report = read_freeze_frame(
            self.connection
        )

        self.assertEqual(report.status, "stored")
        self.assertEqual(report.trigger_code, "P0171")

        self.assertEqual(
            self.commands,
            [
                b"020200",
                b"020000",
                b"020500",
                b"020C00",
                b"020200",
            ],
        )

        available = {
            reading.name: reading.value
            for reading in report.readings
            if reading.status == "available"
        }

        self.assertEqual(
            available,
            {
                "coolant_temp_f": 194,
                "engine_rpm": 2150,
            },
        )

    def test_empty_scan_stops_immediately(self):

        self.payloads[b"020200"] = EMPTY

        report = read_freeze_frame(
            self.connection
        )

        self.assertEqual(report.status, "empty")
        self.assertEqual(self.commands, [b"020200"])

    def test_no_trigger(self):

        del self.payloads[b"020200"]

        report = read_freeze_frame(
            self.connection
        )

        self.assertEqual(report.status, "unavailable")
        self.assertEqual(len(self.commands), 1)

    def test_no_capabilities(self):

        del self.payloads[b"020000"]

        report = read_freeze_frame(
            self.connection
        )

        self.assertEqual(report.status, "stored")
        self.assertEqual(len(self.commands), 2)

        self.assertTrue(all(
            reading.value is None
            for reading in report.readings
        ))

    def test_unverified_ecu(self):

        self.verify.return_value = None

        report = read_freeze_frame(
            self.connection
        )

        self.assertEqual(report.status, "unavailable")

        self.connection.query.assert_not_called()

    def test_unsupported_protocol(self):

        self.connection.protocol_id.return_value = "6"

        report = read_freeze_frame(
            self.connection
        )

        self.assertEqual(report.status, "unsupported")

        self.connection.query.assert_not_called()

    def test_missing_sensor(self):

        del self.payloads[b"020500"]

        report = read_freeze_frame(
            self.connection
        )

        reading = next(
            item
            for item in report.readings
            if item.name == "coolant_temp_f"
        )

        self.assertIsNone(reading.value)
        self.assertEqual(reading.status, "unavailable")

    def test_malformed_sensor(self):

        self.payloads[b"020500"] = (
            bytes.fromhex("42 05 01 82")
        )

        report = read_freeze_frame(
            self.connection
        )

        reading = next(
            item
            for item in report.readings
            if item.name == "coolant_temp_f"
        )

        self.assertIsNone(reading.value)
        self.assertEqual(reading.status, "error")

    def test_wrong_ecu_sensor_not_combined(self):

        original = self.connection.query.side_effect

        def query(command, force=False):

            if command.command == b"020500":

                return response(
                    self.payloads[b"020500"],
                    transmitter=0x18,
                )

            return original(command, force)

        self.connection.query.side_effect = query

        report = read_freeze_frame(
            self.connection
        )

        reading = next(
            item
            for item in report.readings
            if item.name == "coolant_temp_f"
        )

        self.assertIsNone(reading.value)
        self.assertEqual(reading.status, "error")

    def test_trigger_changes(self):

        original = self.connection.query.side_effect

        def query(command, force=False):

            if (
                command.command == b"020200"
                and self.commands
            ):

                return response(
                    bytes.fromhex("42 02 00 03 01")
                )

            return original(command, force)

        self.connection.query.side_effect = query

        report = read_freeze_frame(
            self.connection
        )

        self.assertEqual(report.status, "error")
        self.assertEqual(report.readings, ())

    def test_cancel_before_scan(self):

        report = read_freeze_frame(
            self.connection,
            stop_requested=lambda: True,
        )

        self.assertEqual(report.status, "unavailable")

        self.connection.query.assert_not_called()

    def test_cancel_between_requests(self):

        report = read_freeze_frame(
            self.connection,
            stop_requested=lambda: bool(self.commands),
        )

        self.assertEqual(report.status, "unavailable")
        self.assertEqual(len(self.commands), 1)

    def test_query_exception(self):

        self.connection.query.side_effect = (
            RuntimeError("Simulated serial failure")
        )

        report = read_freeze_frame(
            self.connection
        )

        self.assertEqual(report.status, "error")


class TestFreezeFrameOwnership(unittest.TestCase):

    def setUp(self):

        self.vehicle = OBDVehicle()
        self.vehicle._connection = MagicMock()

        self.vehicle.poller = MagicMock()
        self.vehicle.poller.is_running.return_value = True
        self.vehicle.poller.stop.return_value = True

        self.vehicle.health = MagicMock()

        connected = patch.object(
            self.vehicle,
            "is_connected",
            return_value=True,
        )

        self.connected = connected.start()

        self.addCleanup(connected.stop)

    def test_exclusive_ownership(self):

        events = []

        self.vehicle.poller.stop.side_effect = (
            lambda **kwargs:
            events.append("stop") or True
        )

        self.vehicle.poller.start.side_effect = (
            lambda: events.append("start")
        )

        def scan(*args, **kwargs):

            events.append("scan")

            return "report"

        with patch(
            "src.obd.freeze_frame_reader.read_freeze_frame",
            side_effect=scan,
        ):

            result = self.vehicle.scan_freeze_frame()

        self.assertEqual(result, "report")

        self.assertEqual(
            events,
            ["stop", "scan", "start"],
        )

    def test_polling_restarts_after_exception(self):

        with patch(
            "src.obd.freeze_frame_reader.read_freeze_frame",
            side_effect=RuntimeError("Simulated error"),
        ):

            with self.assertRaises(RuntimeError):

                self.vehicle.scan_freeze_frame()

        self.vehicle.poller.start.assert_called_once()

    def test_no_scan_if_poller_cannot_stop(self):

        self.vehicle.poller.stop.return_value = False

        with patch(
            "src.obd.freeze_frame_reader.read_freeze_frame",
        ) as scan:

            with self.assertRaises(RuntimeError):

                self.vehicle.scan_freeze_frame()

            scan.assert_not_called()

        self.vehicle.poller.start.assert_not_called()

    def test_no_scan_if_disconnected(self):

        self.connected.return_value = False

        report = self.vehicle.scan_freeze_frame()

        self.assertEqual(
            report.status,
            "unavailable",
        )

        self.vehicle.poller.stop.assert_not_called()

    def test_no_scan_if_cancelled(self):

        report = self.vehicle.scan_freeze_frame(
            stop_requested=lambda: True
        )

        self.assertEqual(
            report.status,
            "unavailable",
        )

        self.vehicle.poller.stop.assert_not_called()


if __name__ == "__main__":
    unittest.main()
