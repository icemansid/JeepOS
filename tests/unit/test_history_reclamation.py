"""Incremental historical storage reclamation tests."""

import sqlite3
import tempfile
import unittest

from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from src.history.capacity import (
    HistoryCapacityError,
    check_capacity,
    database_size,
)

from src.history.retention import (
    main,
    prune,
    reclaim_free_pages,
)

from src.history.store import (
    HistoryRecord,
    HistoryStore,
)


class TestHistoricalReclamation(unittest.TestCase):

    def setUp(self):

        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)

        self.path = Path(directory.name) / "history.sqlite3"
        self.now = datetime.now(timezone.utc)

        with HistoryStore(self.path):
            pass

    def populate(self):

        session = str(uuid4())
        boot = str(uuid4())

        records = [
            HistoryRecord(
                session_id=session,
                boot_id=boot,
                observed_at=self.now - timedelta(days=30),
                monotonic_ns=index * 1_000_000_000,
                clock_quality="ntp",
                source="simulator",
                connection_state="connected",
                payload={
                    "engine_rpm": 750,
                    "test_padding": "x" * 1024,
                },
            )
            for index in range(500)
        ]

        with HistoryStore(self.path) as store:
            store.append_many(records)

        with closing(sqlite3.connect(self.path)) as connection:

            connection.execute(
                """
                UPDATE records
                SET acknowledged_at = ?
                WHERE sequence <= 450
                """,
                (
                    (self.now - timedelta(days=10)).isoformat(),
                ),
            )

            connection.commit()

        result = prune(
            self.path,
            source="simulator",
            now=self.now,
            apply=True,
        )

        self.assertEqual(result["deleted"], 450)
        self.assertEqual(result["pending"], 50)

        return {
            record.record_id
            for record in records[450:]
        }

    def test_new_database_incremental_mode(self):

        with closing(sqlite3.connect(self.path)) as connection:

            mode = connection.execute(
                "PRAGMA auto_vacuum"
            ).fetchone()[0]

        self.assertEqual(mode, 2)

    def test_existing_database_preserved(self):

        with closing(sqlite3.connect(self.path)) as connection:

            connection.execute(
                "PRAGMA journal_mode=DELETE"
            ).fetchone()

            connection.execute("PRAGMA auto_vacuum=NONE")
            connection.execute("VACUUM")

        with HistoryStore(self.path):
            pass

        result = reclaim_free_pages(self.path)

        self.assertFalse(result["supported"])
        self.assertEqual(result["reclaimed_bytes"], 0)

    def test_physical_storage_reclaimed(self):

        self.populate()

        before = self.path.stat().st_size

        result = reclaim_free_pages(
            self.path,
            page_limit=128,
        )

        self.assertTrue(result["supported"])
        self.assertGreater(result["reclaimed_bytes"], 0)
        self.assertLess(self.path.stat().st_size, before)

    def test_pending_identifiers_preserved(self):

        expected = self.populate()

        reclaim_free_pages(self.path)

        with HistoryStore(self.path) as store:

            records = store.records()

            self.assertEqual(
                {record["record_id"] for record in records},
                expected,
            )

            self.assertEqual(store.count(), 50)
            self.assertEqual(store.integrity_check(), "ok")

    def test_capacity_available_after_reclamation(self):

        self.populate()

        threshold = database_size(self.path)

        with self.assertRaises(HistoryCapacityError):

            check_capacity(
                self.path,
                max_bytes=threshold,
                min_free_bytes=0,
            )

        reclaim_free_pages(
            self.path,
            page_limit=128,
        )

        check_capacity(
            self.path,
            max_bytes=threshold,
            min_free_bytes=0,
        )

    def test_empty_database_reclamation(self):

        result = reclaim_free_pages(self.path)

        self.assertTrue(result["supported"])
        self.assertEqual(result["reclaimed_bytes"], 0)

    def test_invalid_limits_rejected(self):

        for limit in (0, -1, 4097, True):

            with self.subTest(limit=limit):

                with self.assertRaises(ValueError):

                    reclaim_free_pages(
                        self.path,
                        page_limit=limit,
                    )

    def test_dry_run_does_not_reclaim(self):

        with patch(
            "src.history.retention.reclaim_free_pages"
        ) as reclaim:

            result = main([
                "--database", str(self.path),
                "--source", "simulator",
                "--reclaim-pages", "128",
            ])

        self.assertEqual(result, 0)
        reclaim.assert_not_called()

    def test_unsynchronized_clock_blocks_maintenance(self):

        with patch(
            "src.history.retention.clock_synchronized",
            return_value=False,
        ), patch(
            "src.history.retention.reclaim_free_pages"
        ) as reclaim:

            result = main([
                "--database", str(self.path),
                "--source", "simulator",
                "--reclaim-pages", "128",
                "--apply",
            ])

        self.assertEqual(result, 2)
        reclaim.assert_not_called()
