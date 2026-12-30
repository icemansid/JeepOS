"""Offline trouble-code backend tests."""

import unittest

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import obd

from obd.protocols import SAE_J1850_VPW

from src.obd.trouble_codes import (
    decode_j1850_codes,
    format_report,
    read_trouble_codes,
    simulated_report,
)


def message(*payloads):
    return SimpleNamespace(
        frames=[
            SimpleNamespace(
                data=bytearray.fromhex(payload)
            )
            for payload in payloads
        ]
    )


class TestDTCDecoding(unittest.TestCase):

    def test_no_codes(self):
        result = decode_j1850_codes(
            [message("43 00 00")],
            0x43,
        )
        self.assertEqual(result, ())

    def test_stored_code(self):
        result = decode_j1850_codes(
            [message("43 01 71")],
            0x43,
        )
        self.assertEqual(result[0].code, "P0171")

    def test_pending_code(self):
        result = decode_j1850_codes(
            [message("47 03 01")],
            0x47,
        )
        self.assertEqual(result[0].code, "P0301")

    def test_code_categories(self):
        result = decode_j1850_codes(
            [
                message(
                    "43 01 71 40 01 80 02 C0 03"
                )
            ],
            0x43,
        )

        self.assertEqual(
            [code.code for code in result],
            ["P0171", "C0001", "B0002", "U0003"],
        )

    def test_padding_ignored(self):
        result = decode_j1850_codes(
            [message("43 01 71 00 00")],
            0x43,
        )
        self.assertEqual(len(result), 1)

    def test_duplicates(self):
        result = decode_j1850_codes(
            [message("43 01 71 01 71")],
            0x43,
        )
        self.assertEqual(len(result), 1)

    def test_multiple_stored_frames(self):
        result = decode_j1850_codes(
            [message("43 01 71", "43 03 01")],
            0x43,
        )
        self.assertEqual(len(result), 2)

    def test_multiple_pending_frames_rejected(self):
        with self.assertRaises(ValueError):
            decode_j1850_codes(
                [message("47 01 71", "47 03 01")],
                0x47,
            )

    def test_wrong_mode(self):
        with self.assertRaises(ValueError):
            decode_j1850_codes(
                [message("47 03 01")],
                0x43,
            )

    def test_missing_messages(self):
        with self.assertRaises(ValueError):
            decode_j1850_codes([], 0x43)

    def test_missing_frames(self):
        with self.assertRaises(ValueError):
            decode_j1850_codes(
                [message()],
                0x43,
            )

    def test_truncated_response(self):
        with self.assertRaises(ValueError):
            decode_j1850_codes(
                [message("43 01")],
                0x43,
            )

    def test_actual_j1850_parser_stored(self):
        parser = SAE_J1850_VPW(
            ["48 6B 10 41 00 BF BE B9 90 00"]
        )

        messages = parser(
            ["48 6B 10 43 01 71 00"]
        )

        result = decode_j1850_codes(
            messages,
            0x43,
        )

        self.assertEqual(result[0].code, "P0171")

    def test_actual_j1850_parser_pending(self):
        parser = SAE_J1850_VPW(
            ["48 6B 10 41 00 BF BE B9 90 00"]
        )

        messages = parser(
            ["48 6B 10 47 03 01 00"]
        )

        result = decode_j1850_codes(
            messages,
            0x47,
        )

        self.assertEqual(result[0].code, "P0301")


class TestDTCRequests(unittest.TestCase):

    def setUp(self):
        self.connection = MagicMock()

        self.connection.status.return_value = (
            obd.OBDStatus.CAR_CONNECTED
        )

        self.connection.protocol_id.return_value = "2"
        self.connection.supports.return_value = True

        self.verification = patch(
            "src.obd.trouble_codes.verify_ecu",
            return_value=object(),
        )

        self.verify = self.verification.start()
        self.addCleanup(self.verification.stop)

    def response(self, command):

        mode = (
            "43" if command.command == b"03"
            else "47"
        )

        return SimpleNamespace(
            command=command,
            messages=[
                message(f"{mode} 00 00")
            ],
        )

    def test_only_read_commands(self):
        self.connection.query.side_effect = self.response

        report = read_trouble_codes(self.connection)

        commands = [
            call.args[0].command
            for call in self.connection.query.call_args_list
        ]

        self.assertEqual(commands, [b"03", b"07"])
        self.assertEqual(report.stored.status, "ok")
        self.assertEqual(report.pending.status, "ok")

    def scan_lines(self, stored, pending):
        parser = SAE_J1850_VPW(["48 6B 10 41 00 BF BE B9 90 00"])
        replies = {b"03": stored, b"07": pending}
        self.connection.query.side_effect = lambda cmd: cmd(
            parser(replies[cmd.command])
        )
        return read_trouble_codes(self.connection)

    def test_adapter_no_data_is_unavailable(self):
        report = self.scan_lines(["NO DATA"], ["NO DATA"])
        for group in (report.stored, report.pending):
            self.assertEqual(group.status, "unavailable")
            self.assertIsNone(group.codes)
            self.assertIn("NO DATA", group.detail)
        self.assertNotIn("No codes returned", format_report(report))

    def test_no_data_does_not_hide_pending_code(self):
        report = self.scan_lines(["NO DATA"], ["48 6B 10 47 03 01 00"])
        self.assertEqual(report.stored.status, "unavailable")
        self.assertEqual(report.pending.status, "ok")
        self.assertEqual(report.pending.codes[0].code, "P0301")

    def test_valid_empty_replies(self):
        report = self.scan_lines(
            ["48 6B 10 43 00 00 00 00 00 00 00"],
            ["48 6B 10 47 00 00 00 00 00 00 00"],
        )
        for group in (report.stored, report.pending):
            self.assertEqual(group.status, "ok")
            self.assertEqual(group.codes, ())

    def test_conflicting_or_error_lines_stay_errors(self):
        report = self.scan_lines(
            ["48 6B 10 43 00 00 00", "NO DATA"],
            ["DATA ERROR"],
        )
        for group in (report.stored, report.pending):
            self.assertEqual(group.status, "error")
            self.assertIsNone(group.codes)

    def test_unverified_ecu(self):
        self.verify.return_value = None

        report = read_trouble_codes(self.connection)

        self.assertEqual(
            report.stored.status,
            "unavailable",
        )

        self.connection.query.assert_not_called()

    def test_unsupported_protocol(self):
        self.connection.protocol_id.return_value = "6"

        report = read_trouble_codes(self.connection)

        self.assertEqual(
            report.stored.status,
            "unsupported",
        )

        self.connection.query.assert_not_called()

    def test_unsupported_commands(self):
        self.connection.supports.return_value = False

        report = read_trouble_codes(self.connection)

        self.assertEqual(
            report.stored.status,
            "unsupported",
        )

        self.connection.query.assert_not_called()

    def test_no_response(self):
        self.connection.query.return_value = None

        report = read_trouble_codes(self.connection)

        self.assertEqual(
            report.stored.status,
            "unavailable",
        )

        self.assertIsNone(report.stored.codes)

    def test_query_exception(self):
        self.connection.query.side_effect = RuntimeError(
            "Simulated failure"
        )

        report = read_trouble_codes(self.connection)

        self.assertEqual(report.stored.status, "error")
        self.assertIsNone(report.stored.codes)


class TestDTCSimulation(unittest.TestCase):

    def test_empty(self):
        report = simulated_report("clear")
        self.assertEqual(report.stored.codes, ())
        self.assertEqual(report.pending.codes, ())

    def test_stored(self):
        report = simulated_report("stored")
        self.assertEqual(
            report.stored.codes[0].code,
            "P0171",
        )

    def test_pending(self):
        report = simulated_report("pending")
        self.assertEqual(
            report.pending.codes[0].code,
            "P0301",
        )

    def test_mixed(self):
        text = format_report(
            simulated_report("mixed")
        )

        self.assertIn("P0171", text)
        self.assertIn("P0301", text)

    def test_unavailable_not_empty(self):
        text = format_report(
            simulated_report("unavailable")
        )

        self.assertIn("UNAVAILABLE", text)
        self.assertNotIn("No codes returned", text)

    def test_invalid_scenario(self):
        with self.assertRaises(ValueError):
            simulated_report("invalid")


if __name__ == "__main__":
    unittest.main()
