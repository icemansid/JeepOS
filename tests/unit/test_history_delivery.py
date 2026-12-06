"""Regression tests for persistent historical delivery."""

import json
import sqlite3
import tempfile
import unittest

from contextlib import closing

from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from src.history.delivery import (
    DeliveryError,
    DeliveryQueue,
    MAX_BATCH_BYTES,
    MAX_BATCH_RECORDS,
)

from src.history.store import (
    HistoryRecord,
    HistoryStore,
)


def new_record(source="obd", rpm=750):

    return HistoryRecord(
        session_id=str(uuid4()),
        boot_id=str(uuid4()),
        observed_at=datetime.now(timezone.utc),
        monotonic_ns=1_000_000,
        clock_quality="ntp",
        source=source,
        connection_state="connected",
        payload={
            "engine_rpm": rpm,
        },
    )


def acknowledgement(batch):

    return {
        "schema_version": 1,
        "batch_id": batch.batch_id,
        "record_ids": list(batch.record_ids),
        "status": "stored",
    }


class TestHistoricalDelivery(unittest.TestCase):

    def setUp(self):

        self.directory = tempfile.TemporaryDirectory()

        self.addCleanup(
            self.directory.cleanup
        )

        self.path = (
            Path(self.directory.name)
            / "history.sqlite3"
        )

        with HistoryStore(self.path):
            pass

        self.queue = DeliveryQueue(self.path)

    def append(self, count=1, source="obd"):

        records = [
            new_record(
                source=source,
                rpm=index,
            )
            for index in range(count)
        ]

        with HistoryStore(self.path) as store:

            store.append_many(records)

        return records

    def test_empty_queue(self):

        self.assertIsNone(
            self.queue.next_batch()
        )

    def test_initial_statistics(self):

        self.assertEqual(
            self.queue.statistics(),
            {
                "total": 0,
                "pending": 0,
                "acknowledged": 0,
            },
        )

    def test_record_order(self):

        records = self.append(5)

        batch = self.queue.next_batch()

        self.assertEqual(
            batch.record_ids,
            tuple(
                record.record_id
                for record in records
            ),
        )

    def test_record_limit(self):

        self.append(MAX_BATCH_RECORDS + 1)

        batch = self.queue.next_batch()

        self.assertEqual(
            batch.count,
            MAX_BATCH_RECORDS,
        )

    def test_configurable_batch_limit(self):

        self.append(10)

        queue = DeliveryQueue(
            self.path,
            max_records=3,
        )

        self.assertEqual(
            queue.next_batch().count,
            3,
        )

    def test_deterministic_retransmission(self):

        self.append(5)

        first = self.queue.next_batch()
        second = self.queue.next_batch()

        self.assertEqual(first, second)

    def test_retransmission_after_reopen(self):

        self.append(5)

        first = self.queue.next_batch()

        reopened = DeliveryQueue(
            self.path
        )

        self.assertEqual(
            first,
            reopened.next_batch(),
        )

    def test_payload_structure(self):

        self.append()

        batch = self.queue.next_batch()

        payload = json.loads(batch.payload)

        self.assertEqual(
            payload["batch_id"],
            batch.batch_id,
        )

        self.assertEqual(
            payload["schema_version"],
            1,
        )

        self.assertEqual(
            payload["source"],
            "obd",
        )

        self.assertEqual(
            len(payload["records"]),
            1,
        )

    def test_original_timestamp_preserved(self):

        records = self.append()

        payload = json.loads(
            self.queue.next_batch().payload
        )

        self.assertEqual(
            datetime.fromisoformat(
                payload["records"][0]["observed_at"]
            ),
            records[0].observed_at,
        )

    def test_zero_value_preserved(self):

        self.append()

        payload = json.loads(
            self.queue.next_batch().payload
        )

        self.assertEqual(
            payload["records"][0]["payload"][
                "engine_rpm"
            ],
            0,
        )

    def test_clock_quality_preserved(self):

        self.append()

        payload = json.loads(
            self.queue.next_batch().payload
        )

        self.assertEqual(
            payload["records"][0]["clock_quality"],
            "ntp",
        )

    def test_source_isolation(self):

        self.append(2, "simulator")
        self.append(3, "obd")
        self.append(4, "mock")

        self.assertEqual(
            self.queue.next_batch().count,
            3,
        )

        self.assertEqual(
            DeliveryQueue(
                self.path,
                source="simulator",
            ).next_batch().count,
            2,
        )

        self.assertEqual(
            DeliveryQueue(
                self.path,
                source="mock",
            ).next_batch().count,
            4,
        )

    def test_acknowledgement(self):

        self.append(5)

        batch = self.queue.next_batch()

        self.assertEqual(
            self.queue.acknowledge(
                batch,
                acknowledgement(batch),
            ),
            5,
        )

        self.assertIsNone(
            self.queue.next_batch()
        )

        self.assertEqual(
            self.queue.statistics(),
            {
                "total": 5,
                "pending": 0,
                "acknowledged": 5,
            },
        )

    def test_duplicate_acknowledgement(self):

        self.append(3)

        batch = self.queue.next_batch()
        ack = acknowledgement(batch)

        self.assertEqual(
            self.queue.acknowledge(batch, ack),
            3,
        )

        self.assertEqual(
            self.queue.acknowledge(batch, ack),
            0,
        )

    def test_incorrect_batch_rejected(self):

        self.append(3)

        batch = self.queue.next_batch()

        ack = acknowledgement(batch)
        ack["batch_id"] = "incorrect"

        with self.assertRaises(DeliveryError):

            self.queue.acknowledge(batch, ack)

        self.assertEqual(
            self.queue.statistics()["pending"],
            3,
        )

    def test_partial_acknowledgement_rejected(self):

        self.append(3)

        batch = self.queue.next_batch()

        ack = acknowledgement(batch)
        ack["record_ids"].pop()

        with self.assertRaises(DeliveryError):

            self.queue.acknowledge(batch, ack)

        self.assertEqual(
            self.queue.statistics()["pending"],
            3,
        )

    def test_broker_confirmation_not_sufficient(self):

        self.append()

        batch = self.queue.next_batch()

        ack = acknowledgement(batch)
        ack["status"] = "received"

        with self.assertRaises(DeliveryError):

            self.queue.acknowledge(batch, ack)

        self.assertEqual(
            self.queue.statistics()["pending"],
            1,
        )

    def test_unsupported_acknowledgement_schema(self):

        self.append()

        batch = self.queue.next_batch()

        ack = acknowledgement(batch)
        ack["schema_version"] = 2

        with self.assertRaises(DeliveryError):

            self.queue.acknowledge(batch, ack)

    def test_new_records_during_delivery(self):

        self.append(3)

        first = self.queue.next_batch()

        new = self.append(2)

        self.queue.acknowledge(
            first,
            acknowledgement(first),
        )

        second = self.queue.next_batch()

        self.assertEqual(
            second.record_ids,
            tuple(
                record.record_id
                for record in new
            ),
        )

    def test_acknowledgement_persistence(self):

        self.append(3)

        batch = self.queue.next_batch()

        self.queue.acknowledge(
            batch,
            acknowledgement(batch),
        )

        reopened = DeliveryQueue(self.path)

        self.assertEqual(
            reopened.statistics()["acknowledged"],
            3,
        )

    def test_acknowledgement_timestamp_preserved(self):

        self.append()

        batch = self.queue.next_batch()
        ack = acknowledgement(batch)

        self.queue.acknowledge(batch, ack)

        with closing(sqlite3.connect(self.path)) as connection:

            first = connection.execute(
                "SELECT acknowledged_at FROM records"
            ).fetchone()[0]

        self.queue.acknowledge(batch, ack)

        with closing(sqlite3.connect(self.path)) as connection:

            second = connection.execute(
                "SELECT acknowledged_at FROM records"
            ).fetchone()[0]

        self.assertEqual(first, second)
        self.assertIsNotNone(first)

    def test_byte_limit(self):

        self.append(10)

        single = DeliveryQueue(
            self.path,
            max_records=1,
        ).next_batch()

        limited = DeliveryQueue(
            self.path,
            max_bytes=single.size,
        ).next_batch()

        self.assertEqual(limited.count, 1)

        self.assertLessEqual(
            limited.size,
            single.size,
        )

    def test_oversized_record_rejected(self):

        self.append()

        queue = DeliveryQueue(
            self.path,
            max_bytes=10,
        )

        with self.assertRaises(DeliveryError):

            queue.next_batch()

        self.assertEqual(
            self.queue.statistics()["pending"],
            1,
        )

    def test_invalid_source(self):

        with self.assertRaises(ValueError):

            DeliveryQueue(
                self.path,
                source="unknown",
            )

    def test_invalid_record_limit(self):

        with self.assertRaises(ValueError):

            DeliveryQueue(
                self.path,
                max_records=MAX_BATCH_RECORDS + 1,
            )

    def test_invalid_byte_limit(self):

        with self.assertRaises(ValueError):

            DeliveryQueue(
                self.path,
                max_bytes=MAX_BATCH_BYTES + 1,
            )

    def test_missing_database_not_created(self):

        missing = self.path.with_name(
            "missing.sqlite3"
        )

        queue = DeliveryQueue(missing)

        with self.assertRaises(
            sqlite3.OperationalError
        ):

            queue.next_batch()

        self.assertFalse(missing.exists())

    def test_acknowledged_records_not_deleted(self):

        self.append(5)

        batch = self.queue.next_batch()

        self.queue.acknowledge(
            batch,
            acknowledgement(batch),
        )

        with HistoryStore(self.path) as store:

            self.assertEqual(store.count(), 5)

    def test_database_integrity(self):

        self.append(5)

        batch = self.queue.next_batch()

        self.queue.acknowledge(
            batch,
            acknowledgement(batch),
        )

        with closing(sqlite3.connect(self.path)) as connection:

            result = connection.execute(
                "PRAGMA integrity_check"
            ).fetchone()[0]

        self.assertEqual(result, "ok")
