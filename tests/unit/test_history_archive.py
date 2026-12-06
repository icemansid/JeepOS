"""Regression tests for historical archive queries."""

import tempfile
import unittest

from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from custom_components.jeepos.archive import (
    extract_measurement,
    query_archive,
)

from custom_components.jeepos.delivery import build_batch
from custom_components.jeepos.receiver import HistoryReceiver


class TestArchiveQuery(unittest.TestCase):

    def setUp(self):

        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)

        self.path = Path(directory.name) / "archive.sqlite3"

        self.receiver = HistoryReceiver(self.path)

        self.start = datetime(
            2026, 12, 6, 12, 0, 0,
            tzinfo=timezone.utc,
        )

        self.end = self.start + timedelta(hours=1)

        self.boot = str(uuid4())
        self.session = str(uuid4())

    def add_record(
        self,
        seconds=0,
        *,
        device="wrangler",
        source="simulator",
        payload=None,
        clock="ntp",
        timestamp=None,
    ):

        observed = timestamp or (
            self.start + timedelta(seconds=seconds)
        ).isoformat()

        if payload is None:

            payload = {
                "engine_rpm": 750,
                "vehicle_speed_mph": 0,
            }

        record = {
            "record_id": str(uuid4()),
            "session_id": self.session,
            "boot_id": self.boot,
            "observed_at": observed,
            "monotonic_ns": seconds * 1000000000,
            "clock_quality": clock,
            "source": source,
            "connection_state": "connected",
            "payload": payload,
        }

        batch = build_batch(source, [record])

        self.receiver.receive(
            device=device,
            source=source,
            payload=batch.payload,
        )

        return record

    def query(self, **changes):

        arguments = {
            "device": "wrangler",
            "source": "simulator",
            "start": self.start,
            "end": self.end,
        }

        arguments.update(changes)

        return query_archive(
            self.path,
            **arguments,
        )

    def test_empty_archive(self):

        self.assertEqual(
            self.query()["count"],
            0,
        )

    def test_legacy_and_zero_values(self):

        self.add_record()

        result = self.query()["points"][0]

        reading = result["measurements"]["vehicle_speed_mph"]

        self.assertEqual(reading["value"], 0)
        self.assertEqual(reading["status"], "legacy")

        self.assertIsNone(
            result["measurements"]["battery_voltage"]["value"]
        )

    def test_structured_payload(self):

        self.add_record(
            payload={
                "schema_version": 1,
                "polling_profile": "standard",
                "sensors": {
                    "engine_rpm": {
                        "value": 850,
                        "status": "fresh",
                        "timestamp": self.start.isoformat(),
                    },
                    "coolant_temp_f": {
                        "value": 190,
                        "status": "stale",
                        "timestamp": self.start.isoformat(),
                    },
                },
            }
        )

        result = self.query()["points"][0]["measurements"]

        self.assertEqual(
            result["engine_rpm"]["value"],
            850,
        )

        self.assertIsNone(
            result["coolant_temp_f"]["value"]
        )

        self.assertEqual(
            result["coolant_temp_f"]["status"],
            "stale",
        )

    def test_invalid_values(self):

        for value in (
            True,
            "750",
            float("nan"),
            float("inf"),
            10**400,
        ):

            with self.subTest(value=value):

                result = extract_measurement(
                    {"engine_rpm": value},
                    "engine_rpm",
                )

                self.assertIsNone(result["value"])
                self.assertEqual(result["status"], "invalid")

    def test_unsupported_measurement(self):

        result = extract_measurement(
            {
                "schema_version": 1,
                "sensors": {
                    "engine_rpm": {
                        "status": "unsupported",
                        "value": None,
                    },
                },
            },
            "engine_rpm",
        )

        self.assertEqual(result["status"], "unsupported")
        self.assertIsNone(result["value"])

    def test_original_timestamp_and_clock_quality(self):

        record = self.add_record(clock="unverified")

        point = self.query()["points"][0]

        self.assertEqual(
            point["observed_at"],
            record["observed_at"],
        )

        self.assertEqual(
            point["clock_quality"],
            "unverified",
        )

        self.assertEqual(
            point["session_id"],
            self.session,
        )

    def test_chronological_order_and_boundaries(self):

        self.add_record(30)
        first = self.add_record(0)
        self.add_record(10)
        self.add_record(3600)

        result = self.query()

        self.assertEqual(result["count"], 3)

        self.assertEqual(
            result["points"][0]["record_id"],
            first["record_id"],
        )

        timestamps = [
            point["timestamp"]
            for point in result["points"]
        ]

        self.assertEqual(timestamps, sorted(timestamps))

    def test_timezone_offsets(self):

        record = self.add_record(
            timestamp="2026-12-06T06:00:00-06:00",
        )

        point = self.query()["points"][0]

        self.assertEqual(
            point["observed_at"],
            record["observed_at"],
        )

        self.assertEqual(
            point["timestamp"],
            self.start.isoformat(),
        )

    def test_device_and_source_isolation(self):

        self.add_record()

        self.add_record(
            source="obd",
        )

        self.add_record(
            device="other",
        )

        self.assertEqual(self.query()["count"], 1)

        self.assertEqual(
            self.query(source="obd")["count"],
            1,
        )

    def test_measurement_selection(self):

        self.add_record()

        result = self.query(
            measurements=["engine_rpm"],
        )

        self.assertEqual(
            set(result["points"][0]["measurements"]),
            {"engine_rpm"},
        )

    def test_bounded_results(self):

        for index in range(3):
            self.add_record(index)

        result = self.query(limit=2)

        self.assertTrue(result["truncated"])
        self.assertEqual(result["count"], 2)

        self.assertFalse(
            self.query(limit=3)["truncated"]
        )

    def test_invalid_queries(self):

        cases = [
            {"limit": 0},
            {"limit": 5001},
            {"limit": True},
            {"measurements": []},
            {"measurements": ["unknown"]},
            {"measurements": ["engine_rpm", "engine_rpm"]},
            {"end": self.start},
            {"end": self.start + timedelta(days=2)},
            {"start": self.start.replace(tzinfo=None)},
        ]

        for arguments in cases:

            with self.subTest(arguments=arguments):

                with self.assertRaises(ValueError):
                    self.query(**arguments)

    def test_missing_database_not_created(self):

        missing = self.path.parent / "missing.sqlite3"

        with self.assertRaises(FileNotFoundError):

            query_archive(
                missing,
                device="wrangler",
                source="simulator",
                start=self.start,
                end=self.end,
            )

        self.assertFalse(missing.exists())

    def test_archive_preserved(self):

        self.add_record()
        self.add_record(1)

        self.query()
        self.query(limit=1)

        self.assertEqual(
            self.receiver.count(
                device="wrangler",
                source="simulator",
            ),
            2,
        )

        self.assertEqual(
            self.receiver.integrity_check(),
            "ok",
        )


if __name__ == "__main__":
    unittest.main()
