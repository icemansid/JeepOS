"""GPS system clock correction policy tests."""

import subprocess
import unittest

from dataclasses import replace
from datetime import datetime, timedelta
from unittest.mock import patch

from src.gps.clock import EPOCH, GPSAnchor
from src.gps import clock_policy as policy


class TestPolicy(unittest.TestCase):

    def setUp(self):

        wall = datetime.fromisoformat(
            "2026-12-12T20:05:21.978284-06:00"
        )

        self.gps = datetime.fromisoformat(
            "2026-12-12T20:11:34.001549-06:00"
        )

        ns = 91_915_000_000

        offset = (
            (self.gps - EPOCH)
            // timedelta(microseconds=1)
            - ns // 1000
        )

        self.b = GPSAnchor("A", offset, ns)

        self.a = GPSAnchor(
            "A",
            offset + 2459,
            30_412_000_000,
        )

        self.args = dict(
            a=self.a,
            b=self.b,
            boot="A",
            now_ns=ns,
            wall=wall,
            ntp=False,
        )

    def check(self, expected, **changes):

        self.assertEqual(
            policy.decide(**(self.args | changes)),
            expected,
        )

    def test_offline(self):

        self.check("WOULD ADVANCE 372.023 seconds")

    def test_ntp(self):

        self.check("SKIP NTP", ntp=True)
        self.check("SKIP unknown", ntp=None)

    def test_references(self):

        self.check("WAIT", a=None)
        self.check("REJECT boot", boot="B")
        self.check("REJECT spacing", a=self.b)

        bad = replace(
            self.a,
            offset_us=self.b.offset_us + 100001,
        )

        self.check(
            "REJECT disagreement",
            a=bad,
        )

    def test_age(self):

        self.check(
            "REJECT age",
            now_ns=self.b.last_ns - 1,
        )

        self.check(
            "REJECT age",
            now_ns=self.b.last_ns + 90_000_000_001,
        )

    def test_limits(self):

        self.check(
            "SKIP backward",
            wall=self.gps + timedelta(seconds=1),
        )

        self.check(
            "SKIP accurate",
            wall=self.gps - timedelta(seconds=1),
        )

        self.check(
            "REJECT range",
            wall=self.gps - timedelta(days=7, seconds=1),
        )

    @patch.object(policy, "SYNC_MARKER")
    @patch.object(policy.subprocess, "run")
    def test_marker(self, run, marker):

        self.assertIs(
            policy.ntp_status(),
            True,
        )

        marker.stat.side_effect = PermissionError()

        self.assertIsNone(
            policy.ntp_status()
        )

        run.assert_not_called()

    @patch.object(policy, "SYNC_MARKER")
    @patch.object(policy.subprocess, "run")
    def test_probe(self, run, marker):

        marker.stat.side_effect = FileNotFoundError()

        for value, expected in [
            ("yes", True),
            ("no", False),
            ("", None),
        ]:

            run.return_value.stdout = value

            self.assertIs(
                policy.ntp_status(),
                expected,
            )

        run.side_effect = subprocess.TimeoutExpired(
            "timedatectl", 3
        )

        self.assertIsNone(
            policy.ntp_status()
        )
