"""Historical retention safety regression tests."""

import sqlite3
import tempfile
import unittest

from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from src.history.retention import main, prune
from src.history.store import HistoryRecord, HistoryStore


class TestHistoricalRetention(unittest.TestCase):

    def setUp(self):

        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)

        self.path = Path(directory.name) / "history.sqlite3"

        self.now = datetime(
            2026, 12, 6, 18, 0,
            tzinfo=timezone.utc,
        )

        self.old = self.now - timedelta(days=30)
        self.recent = self.now - timedelta(days=1)

        with HistoryStore(self.path):
            pass

    def add_record(
        self,
        acknowledged=None,
        source="simulator",
    ):

        record = HistoryRecord(
            session_id=str(uuid4()),
            boot_id=str(uuid4()),
            observed_at=self.old,
            monotonic_ns=0,
            clock_quality="ntp",
            source=source,
            connection_state="connected",
            payload={"engine_rpm": 750},
        )

        with HistoryStore(self.path) as store:
            store.append_many([record])

        if isinstance(acknowledged, datetime):
            acknowledged = acknowledged.isoformat()

        with closing(sqlite3.connect(self.path)) as connection:

            connection.execute(
                """
                UPDATE records
                SET acknowledged_at = ?
                WHERE record_id = ?
                """,
                (acknowledged, record.record_id),
            )

            connection.commit()

        return record.record_id

    def ids(self):

        with closing(sqlite3.connect(self.path)) as connection:

            return {
                row[0]
                for row in connection.execute(
                    "SELECT record_id FROM records"
                )
            }

    def cleanup_records(self, **kwargs):

        return prune(
            self.path,
            source="simulator",
            now=self.now,
            **kwargs,
        )

    def test_dry_run_preserves_records(self):

        identifier = self.add_record(self.old)

        result = self.cleanup_records()

        self.assertEqual(result["eligible"], 1)
        self.assertEqual(result["deleted"], 0)
        self.assertIn(identifier, self.ids())

    def test_old_acknowledged_record_deleted(self):

        identifier = self.add_record(self.old)

        result = self.cleanup_records(apply=True)

        self.assertEqual(result["deleted"], 1)
        self.assertNotIn(identifier, self.ids())

    def test_pending_record_never_deleted(self):

        identifier = self.add_record()

        result = self.cleanup_records(apply=True)

        self.assertEqual(result["deleted"], 0)
        self.assertEqual(result["pending"], 1)
        self.assertIn(identifier, self.ids())

    def test_recent_acknowledgement_preserved(self):

        identifier = self.add_record(self.recent)

        self.cleanup_records(apply=True)

        self.assertIn(identifier, self.ids())

    def test_future_acknowledgement_preserved(self):

        identifier = self.add_record(
            self.now + timedelta(days=30)
        )

        self.cleanup_records(apply=True)

        self.assertIn(identifier, self.ids())

    def test_invalid_acknowledgement_preserved(self):

        first = self.add_record("invalid")
        second = self.add_record("2020-01-01T00:00:00")
        third = self.add_record("0")

        self.cleanup_records(apply=True)

        self.assertEqual(
            self.ids(),
            {first, second, third},
        )

    def test_source_isolation(self):

        other = self.add_record(
            self.old,
            source="obd",
        )

        self.add_record(self.old)

        result = self.cleanup_records(apply=True)

        self.assertEqual(result["deleted"], 1)
        self.assertEqual(self.ids(), {other})

    def test_bounded_deletion(self):

        for _ in range(5):
            self.add_record(self.old)

        result = self.cleanup_records(
            limit=2,
            apply=True,
        )

        self.assertEqual(result["eligible"], 5)
        self.assertEqual(result["deleted"], 2)
        self.assertEqual(len(self.ids()), 3)

    def test_cutoff_boundary(self):

        expired = self.add_record(
            self.now - timedelta(days=7)
        )

        retained = self.add_record(
            self.now - timedelta(days=7) + timedelta(seconds=1)
        )

        result = self.cleanup_records(apply=True)

        self.assertEqual(result["deleted"], 1)
        self.assertNotIn(expired, self.ids())
        self.assertIn(retained, self.ids())

    def test_invalid_configuration(self):

        with self.assertRaises(ValueError):
            self.cleanup_records(keep_days=0)

        with self.assertRaises(ValueError):
            self.cleanup_records(limit=0)

    def test_missing_database_not_created(self):

        missing = self.path.parent / "missing.sqlite3"

        with self.assertRaises(FileNotFoundError):
            prune(
                missing,
                source="simulator",
                apply=True,
                now=self.now,
            )

        self.assertFalse(missing.exists())

    def test_insecure_database_rejected(self):

        self.path.chmod(0o644)

        with self.assertRaises(ValueError):
            self.cleanup_records(apply=True)

    def test_unsynchronized_clock_blocks_deletion(self):

        identifier = self.add_record(self.old)

        with patch(
            "src.history.retention.clock_synchronized",
            return_value=False,
        ):

            result = main([
                "--database", str(self.path),
                "--source", "simulator",
                "--apply",
            ])

        self.assertEqual(result, 2)
        self.assertIn(identifier, self.ids())

    def test_database_integrity_after_cleanup(self):

        self.add_record(self.old)
        self.add_record()

        self.cleanup_records(apply=True)

        with HistoryStore(self.path) as store:
            self.assertEqual(store.integrity_check(), "ok")
            self.assertEqual(store.count(), 1)
