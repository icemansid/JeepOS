"""Historical recording storage protection tests."""

import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from src.history.capacity import (
    CapacityLimitedStore,
    HistoryCapacityError,
    check_capacity,
    database_size,
)
from src.history.runtime import default_database_path


class TestHistoricalCapacity(unittest.TestCase):

    def setUp(self):

        self.directory = tempfile.TemporaryDirectory()

        self.addCleanup(self.directory.cleanup)

        self.path = (
            Path(self.directory.name) / "history.sqlite3"
        )

    def test_missing_database(self):

        self.assertEqual(database_size(self.path), 0)

    def test_auxiliary_files_included(self):

        self.path.write_bytes(b"x" * 100)

        Path(
            str(self.path) + "-wal"
        ).write_bytes(b"x" * 50)

        Path(
            str(self.path) + "-shm"
        ).write_bytes(b"x" * 25)

        self.assertEqual(database_size(self.path), 175)

    def test_capacity_rejected(self):

        self.path.write_bytes(b"x" * 100)

        with self.assertRaises(HistoryCapacityError):

            check_capacity(
                self.path,
                max_bytes=100,
                min_free_bytes=0,
            )

    def test_capacity_accepted(self):

        self.path.write_bytes(b"x" * 50)

        check_capacity(
            self.path,
            max_bytes=100,
            min_free_bytes=0,
        )

    def test_low_space_rejected(self):

        with patch(
            "src.history.capacity.available_space",
            return_value=100,
        ):

            with self.assertRaises(HistoryCapacityError):

                check_capacity(
                    self.path,
                    min_free_bytes=101,
                )

    def test_database_creation_guard(self):

        with patch(
            "src.history.capacity.available_space",
            return_value=0,
        ):

            with self.assertRaises(HistoryCapacityError):

                CapacityLimitedStore(self.path)

        self.assertFalse(self.path.exists())

    def test_guard_rechecked_before_write(self):

        with CapacityLimitedStore(
            self.path,
            min_free_bytes=100,
        ) as store:

            with patch(
                "src.history.capacity.available_space",
                return_value=0,
            ):

                with self.assertRaises(
                    HistoryCapacityError
                ):
                    store.append_many([])

            self.assertEqual(store.count(), 0)

    def test_invalid_database_threshold(self):

        with self.assertRaises(ValueError):

            CapacityLimitedStore(
                self.path,
                max_bytes=0,
            )

    def test_separate_source_databases(self):

        paths = {
            default_database_path(source)
            for source in (
                "obd",
                "simulator",
                "mock",
            )
        }

        self.assertEqual(len(paths), 3)

    def test_unknown_source_rejected(self):

        with self.assertRaises(ValueError):

            default_database_path("invalid")
