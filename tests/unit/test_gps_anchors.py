"""Persistent GPS time reference tests."""

import tempfile
import unittest

from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.gps.anchors import load, save


class TestAnchors(unittest.TestCase):

    def setUp(self):

        tmp = tempfile.TemporaryDirectory()

        self.addCleanup(tmp.cleanup)

        self.db = (
            Path(tmp.name)
            / "clock/anchors.sqlite3"
        )

        self.t = datetime(
            2026, 12, 13,
            tzinfo=timezone.utc,
        )

        self.rows = [
            (
                "A",
                i * 10**9,
                self.t + timedelta(seconds=i),
            )
            for i in range(1, 6)
        ]

    def test_reopen(self):

        a = save(self.rows, self.db)

        self.assertEqual(
            save(self.rows, self.db),
            a,
        )

        b = load("A", 0, self.db)

        self.assertEqual(
            b.reconstruct("A", 0),
            self.t,
        )

    def test_scope(self):

        self.assertIsNone(
            load("A", 0, self.db)
        )

        a = save(self.rows, self.db)

        self.assertIsNone(
            load("B", 0, self.db)
        )

        self.assertIsNone(
            load("A", a.last_ns + 1, self.db)
        )

    def test_conflict(self):

        a = save(self.rows, self.db)

        with self.assertRaises(ValueError):

            save([
                (
                    b,
                    n,
                    t + timedelta(days=2),
                )
                for b, n, t in self.rows
            ], self.db)

        self.assertEqual(
            load("A", 0, self.db),
            a,
        )

    def test_invalid(self):

        with self.assertRaises(ValueError):
            save(self.rows[:3], self.db)

        self.assertFalse(self.db.exists())

    def test_nearest(self):

        later = save([
            (
                b,
                n + 10**10,
                t + timedelta(seconds=10),
            )
            for b, n, t in self.rows
        ], self.db)

        first = save(self.rows, self.db)

        self.assertEqual(
            load("A", 1, self.db),
            first,
        )

        self.assertEqual(
            load(
                "A",
                first.last_ns + 1,
                self.db,
            ),
            later,
        )
