"""Background historical recorder regression tests."""

import tempfile
import time
import unittest

from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Event

from src.history.recorder import HistoricalRecorder
from src.history.store import HistoryStore
from src.obd.telemetry import VehicleTelemetry


class TestHistoricalRecorder(unittest.TestCase):

    def setUp(self):

        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)

        self.path = (
            Path(self.directory.name)
            / "history.sqlite3"
        )

        self.now = datetime(
            2026, 12, 6, 18, 0,
            tzinfo=timezone.utc,
        )

    def recorder(self, **options):

        settings = {
            "source": "simulator",
            "boot_id": "test-boot",
        }

        settings.update(options)

        recorder = HistoricalRecorder(
            self.path,
            **settings,
        )

        self.addCleanup(recorder.stop)

        return recorder

    def offer(
        self,
        recorder,
        second=0,
        state="connected",
        rpm=750,
    ):

        timestamp = self.now + timedelta(
            seconds=second
        )

        telemetry = VehicleTelemetry(
            timestamp=timestamp,
            engine_rpm=rpm,
            vehicle_speed_mph=0,
            coolant_temp_f=190,
            battery_voltage=14.2,
        )

        return recorder.offer(
            telemetry,
            state,
            observed_at=timestamp,
            monotonic_ns=int(
                second * 1000000000
            ),
        )

    def records(self):

        with HistoryStore(self.path) as store:

            return store.records()

    def test_recording_disabled_before_start(self):

        recorder = self.recorder()

        self.assertFalse(
            self.offer(recorder)
        )

    def test_start_and_stop(self):

        recorder = self.recorder()

        self.assertTrue(recorder.start())
        self.assertTrue(recorder.is_running())

        self.assertTrue(recorder.stop())
        self.assertFalse(recorder.is_running())

    def test_duplicate_start(self):

        recorder = self.recorder()

        self.assertTrue(recorder.start())
        self.assertFalse(recorder.start())

    def test_recording_interval(self):

        recorder = self.recorder()

        recorder.start()

        self.assertTrue(
            self.offer(recorder, 0)
        )

        self.assertFalse(
            self.offer(recorder, 0.25)
        )

        self.assertFalse(
            self.offer(recorder, 0.75)
        )

        self.assertTrue(
            self.offer(recorder, 1)
        )

        self.assertTrue(recorder.stop())

        self.assertEqual(len(self.records()), 2)

    def test_flush_partial_batch(self):

        recorder = self.recorder(
            batch_size=100,
        )

        recorder.start()

        for second in range(3):

            self.assertTrue(
                self.offer(recorder, second)
            )

        self.assertTrue(recorder.stop())

        self.assertEqual(len(self.records()), 3)

    def test_recording_metadata(self):

        recorder = self.recorder(
            clock_quality=lambda: "ntp",
        )

        recorder.start()

        self.offer(recorder)
        recorder.stop()

        row = self.records()[0]

        self.assertEqual(
            row["boot_id"],
            "test-boot",
        )

        self.assertEqual(
            row["session_id"],
            recorder.session_id,
        )

        self.assertEqual(
            row["clock_quality"],
            "ntp",
        )

        self.assertEqual(
            row["source"],
            "simulator",
        )

    def test_default_clock_unverified(self):

        recorder = self.recorder()

        recorder.start()

        self.offer(recorder)
        recorder.stop()

        self.assertEqual(
            self.records()[0]["clock_quality"],
            "unverified",
        )

    def test_zero_rpm_preserved(self):

        recorder = self.recorder()

        recorder.start()

        self.offer(recorder, rpm=0)

        recorder.stop()

        reading = self.records()[0]["payload"][
            "sensors"
        ]["engine_rpm"]

        self.assertEqual(reading["value"], 0)
        self.assertEqual(reading["status"], "fresh")

    def test_connection_loss_event(self):

        recorder = self.recorder()

        recorder.start()

        self.assertTrue(
            self.offer(recorder, 0)
        )

        self.assertTrue(
            self.offer(
                recorder,
                1,
                state="reconnecting",
            )
        )

        self.assertFalse(
            self.offer(
                recorder,
                2,
                state="adapter_only",
            )
        )

        recorder.stop()

        rows = self.records()

        self.assertEqual(len(rows), 2)

        self.assertEqual(
            rows[1]["payload"]["record_kind"],
            "connection_event",
        )

        self.assertIsNone(
            rows[1]["payload"]["sensors"][
                "engine_rpm"
            ]["value"]
        )

    def test_recording_recovers(self):

        recorder = self.recorder()

        recorder.start()

        self.offer(recorder, 0)

        self.offer(
            recorder,
            1,
            state="reconnecting",
        )

        self.assertTrue(
            self.offer(recorder, 2)
        )

        recorder.stop()

        rows = self.records()

        self.assertEqual(len(rows), 3)

        self.assertEqual(
            rows[2]["payload"]["record_kind"],
            "telemetry",
        )

    def test_idle_connection_events_coalesced(self):

        recorder = self.recorder()

        recorder.start()

        self.assertTrue(
            self.offer(
                recorder,
                0,
                state="connecting",
            )
        )

        for second in range(1, 20):

            self.assertFalse(
                self.offer(
                    recorder,
                    second,
                    state="reconnecting",
                )
            )

        recorder.stop()

        self.assertEqual(len(self.records()), 1)

    def test_statistics(self):

        recorder = self.recorder()

        recorder.start()

        for second in range(10):

            self.offer(recorder, second)

        recorder.stop()

        result = recorder.statistics()

        self.assertEqual(result["accepted"], 10)
        self.assertEqual(result["written"], 10)
        self.assertEqual(result["failed"], 0)
        self.assertEqual(result["dropped"], 0)

    def test_unique_sessions(self):

        first = self.recorder()
        second = self.recorder()

        self.assertNotEqual(
            first.session_id,
            second.session_id,
        )

    def test_offer_after_stop(self):

        recorder = self.recorder()

        recorder.start()
        recorder.stop()

        self.assertFalse(
            self.offer(recorder)
        )

    def test_queue_is_bounded(self):

        entered = Event()
        release = Event()

        def blocked_store(path):

            entered.set()
            release.wait(3)

            return HistoryStore(path)

        recorder = self.recorder(
            queue_size=1,
            store_factory=blocked_store,
        )

        recorder.start()

        try:

            self.assertTrue(
                entered.wait(2)
            )

            self.assertTrue(
                self.offer(recorder, 0)
            )

            self.assertFalse(
                self.offer(recorder, 1)
            )

            self.assertEqual(
                recorder.statistics()["dropped"],
                1,
            )

        finally:

            release.set()

        self.assertTrue(recorder.stop())

    def test_database_failure_isolated(self):

        def failing_store(path):

            raise OSError(
                "Simulated database failure"
            )

        recorder = self.recorder(
            store_factory=failing_store,
        )

        with self.assertLogs(
            "src.history.recorder",
            level="ERROR",
        ):

            recorder.start()

            self.assertFalse(
                recorder.stop()
            )

        self.assertFalse(recorder.is_running())

        self.assertTrue(
            recorder.statistics()["worker_failed"]
        )

    def test_timed_flush(self):

        recorder = self.recorder(
            batch_size=100,
            flush_interval=0.2,
        )

        recorder.start()

        self.offer(recorder)

        deadline = time.monotonic() + 3

        while time.monotonic() < deadline:

            if recorder.statistics()["written"] == 1:
                break

            time.sleep(0.05)

        self.assertEqual(
            recorder.statistics()["written"],
            1,
        )

    def test_invalid_interval(self):

        with self.assertRaises(ValueError):

            self.recorder(interval=0)


if __name__ == "__main__":
    unittest.main()
