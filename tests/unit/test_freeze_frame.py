"""Offline freeze-frame decoding regression tests."""

import json
import unittest

from src.obd.freeze_frame import (
    SENSORS,
    build_report,
    decode_capabilities,
    decode_reading,
    decode_trigger,
    report_json,
    request_bytes,
    response_data,
    simulated_report,
)


class TestFreezeFrameDecoding(unittest.TestCase):

    def test_request_frame_number(self):

        self.assertEqual(
            request_bytes(0x02),
            bytes.fromhex("02 02 00"),
        )

    def test_all_requests_read_only(self):

        for pid in (0x00, 0x02, *SENSORS):

            with self.subTest(pid=pid):

                request = request_bytes(pid)

                self.assertEqual(request[0], 0x02)
                self.assertEqual(request[2], 0x00)
                self.assertEqual(len(request), 3)

    def test_unknown_pid(self):

        with self.assertRaises(ValueError):
            request_bytes(0xFF)

    def test_stored_trigger(self):

        self.assertEqual(
            decode_trigger(bytes.fromhex(
                "42 02 00 01 71"
            )),
            "P0171",
        )

    def test_empty_trigger(self):

        self.assertIsNone(
            decode_trigger(bytes.fromhex(
                "42 02 00 00 00"
            ))
        )

    def test_code_categories(self):

        cases = {
            "01 71": "P0171",
            "41 23": "C0123",
            "81 23": "B0123",
            "C1 23": "U0123",
        }

        for encoded, expected in cases.items():

            with self.subTest(code=expected):

                self.assertEqual(
                    decode_trigger(bytes.fromhex(
                        "42 02 00 " + encoded
                    )),
                    expected,
                )

    def test_wrong_service(self):

        with self.assertRaises(ValueError):

            decode_trigger(bytes.fromhex(
                "41 02 00 01 71"
            ))

    def test_wrong_pid(self):

        with self.assertRaises(ValueError):

            decode_trigger(bytes.fromhex(
                "42 03 00 01 71"
            ))

    def test_wrong_frame(self):

        with self.assertRaises(ValueError):

            decode_trigger(bytes.fromhex(
                "42 02 01 01 71"
            ))

    def test_short_response(self):

        with self.assertRaises(ValueError):

            decode_trigger(bytes.fromhex(
                "42 02 00 01"
            ))

    def test_long_response(self):

        with self.assertRaises(ValueError):

            decode_trigger(bytes.fromhex(
                "42 02 00 01 71 FF"
            ))

    def test_invalid_response_type(self):

        with self.assertRaises(ValueError):

            response_data(
                "42 02 00 01 71",
                0x02,
                2,
            )

    def test_rpm(self):

        reading = decode_reading(
            0x0C,
            bytes.fromhex("42 0C 00 21 98"),
        )

        self.assertEqual(reading.value, 2150)

    def test_speed(self):

        reading = decode_reading(
            0x0D,
            bytes.fromhex("42 0D 00 48"),
        )

        self.assertAlmostEqual(
            reading.value,
            44.7387,
            places=4,
        )

    def test_temperature(self):

        reading = decode_reading(
            0x05,
            bytes.fromhex("42 05 00 82"),
        )

        self.assertEqual(reading.value, 194)

    def test_fuel_trim(self):

        reading = decode_reading(
            0x06,
            bytes.fromhex("42 06 00 98"),
        )

        self.assertEqual(reading.value, 18.75)

    def test_valid_zero(self):

        reading = decode_reading(
            0x0C,
            bytes.fromhex("42 0C 00 00 00"),
        )

        self.assertEqual(reading.value, 0)
        self.assertEqual(reading.status, "available")

    def test_missing_reading(self):

        reading = decode_reading(0x05, None)

        self.assertIsNone(reading.value)
        self.assertEqual(reading.status, "unavailable")

    def test_invalid_reading(self):

        reading = decode_reading(
            0x05,
            bytes.fromhex("42 05 00"),
        )

        self.assertIsNone(reading.value)
        self.assertEqual(reading.status, "error")

    def test_capability_bitmap(self):

        supported = decode_capabilities(
            bytes.fromhex("42 00 00 80 10 00 00")
        )

        self.assertEqual(supported, frozenset({1, 12}))

    def test_unsupported_sensor(self):

        report = build_report(
            bytes.fromhex("42 02 00 01 71"),
            {},
            supported={0x0C},
        )

        for reading in report.readings:

            expected = (
                "unavailable"
                if reading.name == "engine_rpm"
                else "unsupported"
            )

            self.assertEqual(reading.status, expected)


class TestFreezeFrameReports(unittest.TestCase):

    def test_stored_report(self):

        report = simulated_report("stored")

        self.assertEqual(report.status, "stored")
        self.assertEqual(report.trigger_code, "P0171")
        self.assertEqual(len(report.readings), 12)

        self.assertTrue(all(
            reading.status == "available"
            for reading in report.readings
        ))

    def test_empty_report(self):

        report = simulated_report("empty")

        self.assertEqual(report.status, "empty")
        self.assertIsNone(report.trigger_code)
        self.assertEqual(report.readings, ())

    def test_unavailable_not_empty(self):

        report = simulated_report("unavailable")

        self.assertEqual(report.status, "unavailable")
        self.assertEqual(report.readings, ())

    def test_malformed_not_empty(self):

        report = simulated_report("malformed")

        self.assertEqual(report.status, "error")
        self.assertEqual(report.readings, ())

    def test_partial_report(self):

        report = simulated_report("partial")

        statuses = [
            reading.status
            for reading in report.readings
        ]

        self.assertEqual(report.status, "stored")
        self.assertEqual(statuses.count("available"), 9)
        self.assertEqual(statuses.count("unavailable"), 2)
        self.assertEqual(statuses.count("error"), 1)

    def test_simulator_identified(self):

        report = simulated_report("stored")

        self.assertEqual(report.source, "simulator")

    def test_json_report(self):

        report = simulated_report("stored")

        result = json.loads(report_json(report))

        self.assertEqual(result["trigger_code"], "P0171")
        self.assertEqual(result["frame_number"], 0)
        self.assertEqual(len(result["readings"]), 12)

    def test_unknown_scenario(self):

        with self.assertRaises(ValueError):
            simulated_report("invalid")


if __name__ == "__main__":
    unittest.main()
