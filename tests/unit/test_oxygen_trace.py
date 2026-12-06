"""Offline narrowband oxygen sensor capture tests."""

import json
import unittest

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import obd

from obd.protocols import SAE_J1850_VPW

from src.obd.oxygen_trace import (
    CHANNELS,
    capture_json,
    channel_statistics,
    decode_voltage,
    simulated_capture,
    validate_duration,
)

from src.obd.oxygen_reader import (
    capture_oxygen,
    extract_voltage,
)

from src.obd.vehicle import OBDVehicle


def response(payload, transmitter=0x10):

    frames = (
        []
        if payload is None
        else [
            SimpleNamespace(
                data=bytearray(payload),
                tx_id=transmitter,
            )
        ]
    )

    return SimpleNamespace(
        messages=[
            SimpleNamespace(frames=frames)
        ]
    )


class TestOxygenDecoding(unittest.TestCase):

    def test_all_channels(self):

        for channel, pid in CHANNELS.items():

            with self.subTest(channel=channel):

                self.assertEqual(
                    decode_voltage(
                        channel,
                        bytes((0x41, pid, 160, 255)),
                    ),
                    0.8,
                )

    def test_zero_voltage_is_valid(self):

        self.assertEqual(
            decode_voltage(
                "O2_B1S1",
                bytes.fromhex("41 14 00 FF"),
            ),
            0.0,
        )

    def test_trim_byte_not_voltage(self):

        self.assertEqual(
            decode_voltage(
                "O2_B1S1",
                bytes.fromhex("41 14 A0 00"),
            ),
            decode_voltage(
                "O2_B1S1",
                bytes.fromhex("41 14 A0 FF"),
            ),
        )

    def test_wrong_pid(self):

        with self.assertRaises(ValueError):

            decode_voltage(
                "O2_B1S1",
                bytes.fromhex("41 15 A0 FF"),
            )

    def test_wrong_mode(self):

        with self.assertRaises(ValueError):

            decode_voltage(
                "O2_B1S1",
                bytes.fromhex("42 14 A0 FF"),
            )

    def test_short_payload(self):

        with self.assertRaises(ValueError):

            decode_voltage(
                "O2_B1S1",
                bytes.fromhex("41 14 A0"),
            )

    def test_actual_j1850_parser(self):

        protocol = SAE_J1850_VPW([
            "48 6B 10 41 00 BF BE B9 90 00"
        ])

        messages = protocol([
            "48 6B 10 41 14 A0 FF 00"
        ])

        result = obd.commands.O2_B1S1(messages)

        transmitter, voltage = extract_voltage(
            result,
            "O2_B1S1",
        )

        self.assertEqual(transmitter, 0x10)
        self.assertEqual(voltage, 0.8)

    def test_wrong_transmitter(self):

        with self.assertRaises(ValueError):

            extract_voltage(
                response(
                    bytes.fromhex("41 14 A0 FF"),
                    transmitter=0x18,
                ),
                "O2_B1S1",
                expected_ecu=0x10,
            )

    def test_invalid_duration(self):

        for duration in (
            0, -1, 31,
            float("nan"),
            float("inf"),
        ):

            with self.subTest(duration=duration):

                with self.assertRaises(ValueError):

                    validate_duration(duration)


class TestOxygenSimulation(unittest.TestCase):

    def test_normal_capture(self):

        report = simulated_capture()

        self.assertEqual(report.status, "complete")
        self.assertEqual(report.duration, 15.0)
        self.assertEqual(len(report.samples), 120)

        for channel in CHANNELS:

            stats = channel_statistics(
                report,
                channel,
            )

            self.assertEqual(stats["available"], 30)
            self.assertEqual(stats["failed"], 0)

    def test_partial_capture(self):

        report = simulated_capture("partial")

        self.assertTrue(any(
            sample.status == "unavailable"
            for sample in report.samples
        ))

    def test_unsupported_sensor(self):

        report = simulated_capture("unsupported")

        self.assertIn(
            "O2_B2S2",
            report.unsupported,
        )

        self.assertFalse(any(
            sample.channel == "O2_B2S2"
            for sample in report.samples
        ))

    def test_unavailable_capture(self):

        report = simulated_capture("unavailable")

        self.assertEqual(
            report.status,
            "unavailable",
        )

        self.assertEqual(report.samples, ())

        stats = channel_statistics(
            report,
            "O2_B1S1",
        )

        self.assertIsNone(stats["average"])

    def test_engine_off_capture(self):

        report = simulated_capture("engine-off")

        self.assertTrue(all(
            sample.voltage == 1.0
            for sample in report.samples
        ))

    def test_json_report(self):

        result = json.loads(
            capture_json(
                simulated_capture()
            )
        )

        self.assertEqual(
            result["source"],
            "simulator",
        )

        self.assertEqual(
            len(result["samples"]),
            120,
        )

    def test_unknown_scenario(self):

        with self.assertRaises(ValueError):

            simulated_capture("invalid")


class TestOxygenReader(unittest.TestCase):

    def setUp(self):

        self.connection = MagicMock()

        self.connection.protocol_id.return_value = "2"
        self.connection.supports.return_value = True

        self.now = 0.0
        self.commands = []

        def query(command):

            self.commands.append(
                command.command
            )

            pid = int(
                command.command[2:],
                16,
            )

            self.now += 0.1

            return response(
                bytes((0x41, pid, 160, 255))
            )

        self.connection.query.side_effect = query

        verification = patch(
            "src.obd.oxygen_reader.verify_ecu",
            return_value=object(),
        )

        self.verify = verification.start()

        self.addCleanup(verification.stop)

    def wait(self, duration):

        self.now += duration

    def capture(self, **kwargs):

        return capture_oxygen(
            self.connection,
            duration=1.0,
            clock=lambda: self.now,
            wait=self.wait,
            **kwargs,
        )

    def test_round_robin_sampling(self):

        report = self.capture()

        self.assertEqual(report.status, "complete")

        self.assertEqual(
            self.commands[:4],
            [
                b"0114",
                b"0115",
                b"0118",
                b"0119",
            ],
        )

        self.assertEqual(len(report.samples), 8)

    def test_read_only_commands(self):

        self.capture()

        self.assertTrue(all(
            command in {
                b"0114", b"0115",
                b"0118", b"0119",
            }
            for command in self.commands
        ))

        for call in self.connection.query.call_args_list:

            self.assertFalse(
                call.kwargs.get("force", False)
            )

    def test_unsupported_sensor_skipped(self):

        self.connection.supports.side_effect = (
            lambda command:
            command.command != b"0119"
        )

        report = self.capture()

        self.assertIn(
            "O2_B2S2",
            report.unsupported,
        )

        self.assertNotIn(
            b"0119",
            self.commands,
        )

    def test_no_supported_sensors(self):

        self.connection.supports.return_value = False

        report = self.capture()

        self.assertEqual(
            report.status,
            "unsupported",
        )

        self.connection.query.assert_not_called()

    def test_unverified_ecu(self):

        self.verify.return_value = None

        report = self.capture()

        self.assertEqual(
            report.status,
            "unavailable",
        )

        self.connection.query.assert_not_called()

    def test_unsupported_protocol(self):

        self.connection.protocol_id.return_value = "6"

        report = self.capture()

        self.assertEqual(
            report.status,
            "unsupported",
        )

        self.connection.query.assert_not_called()

    def test_cancel_before_capture(self):

        report = self.capture(
            stop_requested=lambda: True
        )

        self.assertEqual(
            report.status,
            "cancelled",
        )

        self.connection.query.assert_not_called()

    def test_cancel_between_requests(self):

        report = self.capture(
            stop_requested=lambda:
            len(self.commands) >= 2
        )

        self.assertEqual(
            report.status,
            "cancelled",
        )

        self.assertEqual(
            len(report.samples),
            2,
        )

    def test_request_exception(self):

        self.connection.query.side_effect = (
            RuntimeError("Simulated serial failure")
        )

        report = self.capture()

        self.assertEqual(
            report.status,
            "error",
        )

    def test_real_sample_timestamps(self):

        report = self.capture()

        times = [
            sample.elapsed
            for sample in report.samples
        ]

        self.assertEqual(times, sorted(times))
        self.assertEqual(times[0], 0.1)


class TestOxygenOwnership(unittest.TestCase):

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

    def test_polling_stops_and_resumes(self):

        events = []

        self.vehicle.poller.stop.side_effect = (
            lambda **kwargs:
            events.append("stop") or True
        )

        self.vehicle.poller.start.side_effect = (
            lambda: events.append("start")
        )

        def capture(*args, **kwargs):

            events.append("capture")

            return "report"

        with patch(
            "src.obd.oxygen_reader.capture_oxygen",
            side_effect=capture,
        ):

            result = self.vehicle.scan_oxygen()

        self.assertEqual(result, "report")

        self.assertEqual(
            events,
            ["stop", "capture", "start"],
        )

    def test_polling_resumes_after_exception(self):

        with patch(
            "src.obd.oxygen_reader.capture_oxygen",
            side_effect=RuntimeError("Simulated failure"),
        ):

            with self.assertRaises(RuntimeError):

                self.vehicle.scan_oxygen()

        self.vehicle.poller.start.assert_called_once()

    def test_capture_blocked_if_poller_cannot_stop(self):

        self.vehicle.poller.stop.return_value = False

        with patch(
            "src.obd.oxygen_reader.capture_oxygen",
        ) as capture:

            with self.assertRaises(RuntimeError):

                self.vehicle.scan_oxygen()

            capture.assert_not_called()

    def test_disconnected_ecu(self):

        self.connected.return_value = False

        report = self.vehicle.scan_oxygen()

        self.assertEqual(
            report.status,
            "unavailable",
        )

        self.vehicle.poller.stop.assert_not_called()


if __name__ == "__main__":
    unittest.main()
