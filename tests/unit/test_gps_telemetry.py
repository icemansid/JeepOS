"""Unit tests for JeepOS GPS telemetry."""

import struct
import unittest
from zoneinfo import ZoneInfo

from src.gps.telemetry import decode


class TestGPS(unittest.TestCase):

    def setUp(self):

        self.p = bytearray(84)

        struct.pack_into(
            "<IH6BIi",
            self.p,
            0,
            123,
            2026,
            12,
            13,
            0,
            0,
            0,
            7,
            20,
            -100000000,
        )

        self.p[20:24] = bytes([3, 1, 0, 10])

        struct.pack_into(
            "<4iI",
            self.p,
            24,
            -970000000,
            440000000,
            0,
            304800,
            3048,
        )

        struct.pack_into(
            "<iiII",
            self.p,
            60,
            22352,
            9000000,
            100,
            50000,
        )

    def test_units(self):

        f = decode(self.p, 1234)

        self.assertEqual(
            (f.latitude, f.longitude),
            (44, -97),
        )

        self.assertEqual(
            (f.speed_mph, f.course_deg),
            (50, 90),
        )

        self.assertEqual(
            (f.altitude_ft, f.hacc_ft),
            (1000, 10),
        )

    def test_time(self):

        t = decode(self.p, 1).utc.astimezone(
            ZoneInfo("America/Chicago")
        )

        self.assertEqual(
            t.strftime("%d %T.%f %Z"),
            "12 17:59:59.900000 CST",
        )

        self.p[11] = 3

        self.assertIsNone(
            decode(self.p, 1).utc
        )

    def test_no_fix(self):

        self.p[21] = 0

        f = decode(self.p, 1)

        self.assertIsNone(f.latitude)
        self.assertIsNone(f.speed_mph)
        self.assertIsNotNone(f.utc)

    def test_2d(self):

        self.p[20] = 2

        self.assertIsNone(
            decode(self.p, 1).altitude_ft
        )

    def test_stationary(self):

        struct.pack_into(
            "<i", self.p, 60, 30
        )

        self.assertIsNone(
            decode(self.p, 1).course_deg
        )

    def test_length(self):

        with self.assertRaises(ValueError):
            decode(bytes(92), 1)
