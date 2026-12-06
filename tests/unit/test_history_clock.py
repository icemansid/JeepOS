"""Historical clock and timestamp regression tests."""

import subprocess
import tempfile
import time
import unittest

from datetime import datetime, timezone
from pathlib import Path
from threading import Event
from unittest.mock import patch
from uuid import uuid4

from src.history.clock import (
    ClockQualityMonitor,
    probe_ntp,
    read_boot_id,
)

from src.history.recorder import HistoricalRecorder
from src.history.store import HistoryStore
from src.obd.telemetry import VehicleTelemetry


class TestClockManagement(unittest.TestCase):

    def test_boot_identifier(self):

        identifier = str(uuid4())

        with tempfile.TemporaryDirectory() as directory:

            path = Path(directory) / "boot_id"

            path.write_text(identifier + "\n")

            self.assertEqual(
                read_boot_id(path),
                identifier,
            )

    def test_invalid_boot_identifier(self):

        with tempfile.TemporaryDirectory() as directory:

            path = Path(directory) / "boot_id"

            path.write_text("invalid")

            with self.assertRaises(ValueError):

                read_boot_id(path)

    @patch("src.history.clock.subprocess.run")
    def test_ntp_synchronized(self, run):

        run.return_value.stdout = "yes\n"

        self.assertTrue(probe_ntp())

    @patch("src.history.clock.subprocess.run")
    def test_ntp_unsynchronized(self, run):

        run.return_value.stdout = "no\n"

        self.assertFalse(probe_ntp())

    @patch("src.history.clock.subprocess.run")
    def test_ntp_timeout(self, run):

        run.side_effect = subprocess.TimeoutExpired(
            "timedatectl",
            2,
        )

        self.assertFalse(probe_ntp())

    @patch("src.history.clock.subprocess.run")
    def test_ntp_command_unavailable(self, run):

        run.side_effect = FileNotFoundError()

        self.assertFalse(probe_ntp())

    def test_initial_quality(self):

        monitor = ClockQualityMonitor()

        self.assertEqual(
            monitor.quality(),
            "unverified",
        )

    def test_successful_refresh(self):

        monitor = ClockQualityMonitor(
            probe=lambda: True,
        )

        self.assertEqual(monitor.refresh(), "ntp")
        self.assertEqual(monitor.quality(), "ntp")

    def test_unsynchronized_refresh(self):

        monitor = ClockQualityMonitor(
            probe=lambda: False,
        )

        monitor.refresh()

        self.assertEqual(
            monitor.quality(),
            "unverified",
        )

    def test_cached_quality_expires(self):

        current = [0.0]

        monitor = ClockQualityMonitor(
            interval=30,
            probe=lambda: True,
            monotonic=lambda: current[0],
        )

        monitor.refresh()

        self.assertEqual(monitor.quality(), "ntp")

        current[0] = 61

        self.assertEqual(
            monitor.quality(),
            "unverified",
        )

    def test_quality_does_not_probe(self):

        calls = []

        def probe():
            calls.append(True)
            return True

        monitor = ClockQualityMonitor(
            probe=probe,
        )

        monitor.refresh()

        for _ in range(100):

            self.assertEqual(
                monitor.quality(),
                "ntp",
            )

        self.assertEqual(len(calls), 1)

    def test_background_monitor(self):

        monitor = ClockQualityMonitor(
            interval=0.01,
            probe=lambda: True,
        )

        self.addCleanup(monitor.stop)

        self.assertTrue(monitor.start())
        self.assertFalse(monitor.start())

        deadline = time.monotonic() + 2

        while time.monotonic() < deadline:

            if monitor.quality() == "ntp":
                break

            time.sleep(0.01)

        self.assertEqual(
            monitor.quality(),
            "ntp",
        )

        self.assertTrue(monitor.stop())

    def test_invalid_interval(self):

        with self.assertRaises(ValueError):

            ClockQualityMonitor(interval=0)


class TestObservationClockQuality(unittest.TestCase):

    def test_quality_preserved_while_queued(self):

        quality = ["unverified"]
        entered = Event()
        release = Event()

        def delayed_store(path):

            entered.set()
            release.wait(3)

            return HistoryStore(path)

        with tempfile.TemporaryDirectory() as directory:

            path = Path(directory) / "history.sqlite3"

            recorder = HistoricalRecorder(
                path,
                source="simulator",
                boot_id="test-boot",
                clock_quality=lambda: quality[0],
                store_factory=delayed_store,
            )

            recorder.start()

            try:

                self.assertTrue(entered.wait(2))

                now = datetime.now(timezone.utc)

                self.assertTrue(
                    recorder.offer(
                        VehicleTelemetry(
                            timestamp=now,
                            engine_rpm=750,
                        ),
                        "connected",
                        observed_at=now,
                    )
                )

                quality[0] = "ntp"

            finally:

                release.set()
                self.assertTrue(recorder.stop())

            with HistoryStore(path) as store:

                row = store.records()[0]

                self.assertEqual(
                    row["clock_quality"],
                    "unverified",
                )

    def test_invalid_quality_falls_back(self):

        with tempfile.TemporaryDirectory() as directory:

            path = Path(directory) / "history.sqlite3"

            recorder = HistoricalRecorder(
                path,
                source="simulator",
                boot_id="test-boot",
                clock_quality=lambda: "invalid",
            )

            recorder.start()

            try:

                now = datetime.now(timezone.utc)

                self.assertTrue(
                    recorder.offer(
                        VehicleTelemetry(
                            timestamp=now,
                            engine_rpm=750,
                        ),
                        "connected",
                        observed_at=now,
                    )
                )

            finally:

                self.assertTrue(recorder.stop())

            with HistoryStore(path) as store:

                self.assertEqual(
                    store.records()[0]["clock_quality"],
                    "unverified",
                )


if __name__ == "__main__":
    unittest.main()
