"""Offline SQLite historical telemetry regression tests."""

import sqlite3
import tempfile
import unittest

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.history.store import (
    HistoryRecord,
    HistoryStore,
    SCHEMA_VERSION,
)


class TestHistoryStore(unittest.TestCase):

    def setUp(self):

        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)

        self.path = Path(
            self.directory.name
        ) / "history.sqlite3"

    def record(self, **changes):

        record = HistoryRecord(
            session_id="test-session",
            boot_id="test-boot",
            observed_at=datetime(
                2026, 12, 6, 18, 0,
                tzinfo=timezone.utc,
            ),
            monotonic_ns=1000000000,
            clock_quality="ntp",
            source="simulator",
            connection_state="connected",
            payload={
                "engine_rpm": 750,
                "vehicle_speed_mph": 0,
                "battery_voltage": 14.2,
                "coolant_temp_f": None,
            },
        )

        return replace(record, **changes)

    def test_empty_database(self):

        with HistoryStore(self.path) as store:
            self.assertEqual(store.count(), 0)
            self.assertEqual(store.records(), [])

    def test_private_permissions(self):

        with HistoryStore(self.path):
            self.assertEqual(
                self.path.stat().st_mode & 0o777,
                0o600,
            )

    def test_insert_and_retrieve(self):

        record = self.record()

        with HistoryStore(self.path) as store:

            self.assertEqual(store.append(record), 1)

            result = store.records()[0]

            self.assertEqual(
                result["record_id"],
                record.record_id,
            )

            self.assertEqual(
                result["payload"],
                record.payload,
            )

            self.assertIsNone(
                result["acknowledged_at"]
            )

    def test_unique_record_identifiers(self):

        self.assertNotEqual(
            self.record().record_id,
            self.record().record_id,
        )

    def test_persistence_after_reopen(self):

        record = self.record()

        with HistoryStore(self.path) as store:
            store.append(record)

        with HistoryStore(self.path) as store:

            self.assertEqual(store.count(), 1)
            self.assertEqual(
                store.records()[0]["record_id"],
                record.record_id,
            )

    def test_batch_insert(self):

        with HistoryStore(self.path) as store:

            records = [
                self.record()
                for _ in range(250)
            ]

            self.assertEqual(
                store.append_many(records),
                250,
            )

            self.assertEqual(store.count(), 250)

    def test_duplicate_batch_rollback(self):

        original = self.record()

        with HistoryStore(self.path) as store:

            store.append(original)

            with self.assertRaises(
                sqlite3.IntegrityError
            ):
                store.append_many([
                    self.record(),
                    original,
                ])

            self.assertEqual(store.count(), 1)

    def test_pagination(self):

        with HistoryStore(self.path) as store:

            store.append_many([
                self.record()
                for _ in range(10)
            ])

            first = store.records(limit=5)

            second = store.records(
                after_sequence=first[-1]["sequence"],
                limit=5,
            )

            self.assertEqual(len(first), 5)
            self.assertEqual(len(second), 5)

            self.assertLess(
                first[-1]["sequence"],
                second[0]["sequence"],
            )

    def test_zero_and_missing_values(self):

        with HistoryStore(self.path) as store:

            store.append(self.record())

            value = store.records()[0]["payload"]

            self.assertEqual(
                value["vehicle_speed_mph"],
                0,
            )

            self.assertIsNone(
                value["coolant_temp_f"]
            )

    def test_nonfinite_payload_rejected(self):

        with HistoryStore(self.path) as store:

            with self.assertRaises(ValueError):

                store.append(self.record(
                    payload={"rpm": float("nan")}
                ))

            self.assertEqual(store.count(), 0)

    def test_naive_timestamp_rejected(self):

        with self.assertRaises(ValueError):

            self.record(
                observed_at=datetime(2026, 12, 6)
            )

    def test_timestamp_normalized_to_utc(self):

        local = datetime(
            2026, 12, 6, 12, 0,
            tzinfo=timezone(timedelta(hours=-6)),
        )

        with HistoryStore(self.path) as store:

            store.append(
                self.record(observed_at=local)
            )

            self.assertEqual(
                store.records()[0]["observed_at"],
                "2026-12-06T18:00:00+00:00",
            )

    def test_invalid_monotonic_timestamp(self):

        for value in (-1, 1.5, True):

            with self.subTest(value=value):

                with self.assertRaises(ValueError):

                    self.record(
                        monotonic_ns=value
                    )

    def test_invalid_clock_quality(self):

        with self.assertRaises(ValueError):
            self.record(clock_quality="unknown")

    def test_invalid_source(self):

        with self.assertRaises(ValueError):
            self.record(source="undefined")

    def test_schema_version(self):

        with HistoryStore(self.path) as store:

            version = store.connection.execute(
                "PRAGMA user_version"
            ).fetchone()[0]

            self.assertEqual(version, SCHEMA_VERSION)

    def test_unsupported_schema(self):

        with HistoryStore(self.path) as store:

            store.connection.execute(
                "PRAGMA user_version=999"
            )

        with self.assertRaises(RuntimeError):

            HistoryStore(self.path)

    def test_integrity_check(self):

        with HistoryStore(self.path) as store:

            store.append(self.record())

            self.assertEqual(
                store.integrity_check(),
                "ok",
            )

    def test_insecure_permissions_rejected(self):

        self.path.touch()
        self.path.chmod(0o644)

        with self.assertRaises(PermissionError):

            HistoryStore(self.path)

    def test_empty_batch(self):

        with HistoryStore(self.path) as store:

            self.assertEqual(
                store.append_many([]),
                0,
            )

            self.assertEqual(store.count(), 0)


if __name__ == "__main__":
    unittest.main()
