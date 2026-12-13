"""GPS clock reconstruction tests."""

import unittest

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from src.gps.clock import GPSAnchor


class TestGPSClock(unittest.TestCase):

    def setUp(self):

        self.boot = "test-boot-A"

        self.base = datetime(
            2026, 12, 8,
            19, 18, 48,
            tzinfo=timezone.utc,
        )

        self.samples = [
            (
                self.boot,
                s * 1_000_000_000 + 64_000_000,
                self.base + timedelta(seconds=s),
            )
            for s in range(14400, 14405)
        ]

        self.anchor = GPSAnchor.build(
            self.samples
        )

    def test_four_hour_reconstruction(self):

        recovered = self.anchor.reconstruct(
            self.boot,
            29_000_000_000,
        )

        expected = self.base + timedelta(
            seconds=29,
            milliseconds=-64,
        )

        self.assertEqual(recovered, expected)

    def test_central_time(self):

        recovered = self.anchor.reconstruct(
            self.boot,
            13170_000_000_000,
        )

        local = recovered.astimezone(
            ZoneInfo("America/Chicago")
        )

        self.assertEqual(
            local.strftime("%Y-%m-%d %H:%M:%S %Z"),
            "2026-12-08 16:58:17 CST",
        )

    def test_wrong_boot(self):

        with self.assertRaises(ValueError):

            self.anchor.reconstruct(
                "different-boot",
                1000,
            )

    def test_future_observation(self):

        with self.assertRaises(ValueError):

            self.anchor.reconstruct(
                self.boot,
                self.anchor.last_ns + 1,
            )

    def test_insufficient_samples(self):

        with self.assertRaises(ValueError):
            GPSAnchor.build(self.samples[:4])

    def test_invalid_gps_time(self):

        samples = list(self.samples)

        boot, ns, _ = samples[-1]

        samples[-1] = (boot, ns, None)

        with self.assertRaises(ValueError):
            GPSAnchor.build(samples)

    def test_gps_time_jump(self):

        samples = list(self.samples)

        boot, ns, utc = samples[-1]

        samples[-1] = (
            boot,
            ns,
            utc + timedelta(days=2),
        )

        with self.assertRaises(ValueError):
            GPSAnchor.build(samples)

    def test_repeated_observation(self):

        samples = list(self.samples)

        samples[-1] = samples[-2]

        with self.assertRaises(ValueError):
            GPSAnchor.build(samples)

    def test_mixed_boot_samples(self):

        samples = list(self.samples)

        _, ns, utc = samples[-1]

        samples[-1] = (
            "different-boot",
            ns,
            utc,
        )

        with self.assertRaises(ValueError):
            GPSAnchor.build(samples)
