"""Historical receiver regression tests."""

import copy
import json
import sqlite3
import tempfile
import unittest

from contextlib import closing
from pathlib import Path

from src.history.delivery import (
    DeliveryQueue,
    MAX_BATCH_BYTES,
    build_batch,
    encode_json,
)

from src.history.receiver import (
    HistoryReceiver,
    ReceiverError,
)

from src.history.store import HistoryStore

from test_history_delivery import new_record


class TestHistoryReceiver(unittest.TestCase):

    def setUp(self):

        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)

        self.directory = Path(directory.name)
        self.sender_path = self.directory / "sender.sqlite3"
        self.receiver_path = self.directory / "receiver.sqlite3"

        with HistoryStore(self.sender_path) as store:

            store.append_many([
                new_record("obd")
                for _ in range(3)
            ])

        self.queue = DeliveryQueue(self.sender_path)
        self.receiver = HistoryReceiver(self.receiver_path)
        self.batch = self.queue.next_batch()
        self.document = json.loads(self.batch.payload)

    def receive(self, payload=None):

        return self.receiver.receive(
            device="wrangler",
            source="obd",
            payload=(
                self.batch.payload
                if payload is None
                else payload
            ),
        )

    def count(self):

        return self.receiver.count(device="wrangler")

    def test_successful_storage(self):

        ack = self.receive()

        self.assertEqual(self.count(), 3)
        self.assertEqual(ack["status"], "stored")
        self.assertEqual(
            self.queue.acknowledge(self.batch, ack), 3
        )

    def test_duplicate_delivery(self):

        first = self.receive()
        second = self.receive()

        self.assertEqual(first, second)
        self.assertEqual(self.count(), 3)

    def test_persistence_after_reopen(self):

        self.receive()

        reopened = HistoryReceiver(self.receiver_path)

        self.assertEqual(
            reopened.count(device="wrangler"), 3
        )

    def test_lost_acknowledgement(self):

        self.receive()

        self.assertEqual(
            self.queue.statistics()["pending"], 3
        )

        self.receiver = HistoryReceiver(self.receiver_path)

        retry = self.queue.next_batch()

        ack = self.receive(retry.payload)

        self.queue.acknowledge(retry, ack)

        self.assertEqual(self.count(), 3)
        self.assertEqual(
            self.queue.statistics()["pending"], 0
        )

    def test_original_record_preserved(self):

        self.receive()

        with closing(
            sqlite3.connect(self.receiver_path)
        ) as connection:

            rows = connection.execute(
                "SELECT record_json FROM received_records"
            ).fetchall()

        received = {
            record["record_id"]: record
            for record in (
                json.loads(row[0]) for row in rows
            )
        }

        expected = {
            record["record_id"]: record
            for record in self.document["records"]
        }

        self.assertEqual(received, expected)

    def test_malformed_json(self):

        with self.assertRaises(ReceiverError):
            self.receive(b"not json")

        self.assertEqual(self.count(), 0)

    def test_duplicate_json_key(self):

        with self.assertRaises(ReceiverError):
            self.receive(b'{"a":1,"a":2}')

    def test_nonfinite_json(self):

        with self.assertRaises(ReceiverError):
            self.receive(b'{"value":NaN}')

    def test_oversized_batch(self):

        with self.assertRaises(ReceiverError):
            self.receive(b"x" * (MAX_BATCH_BYTES + 1))

    def test_incorrect_batch_identity(self):

        self.document["batch_id"] = "incorrect"

        with self.assertRaises(ReceiverError):
            self.receive(encode_json(self.document))

    def test_unsupported_schema(self):

        self.document["schema_version"] = 2

        with self.assertRaises(ReceiverError):
            self.receive(encode_json(self.document))

    def test_duplicate_record_identifier(self):

        record = self.document["records"][0]

        batch = build_batch("obd", [record, record])

        with self.assertRaises(ReceiverError):
            self.receive(batch.payload)

    def test_missing_timestamp(self):

        records = self.document["records"]
        del records[0]["observed_at"]

        with self.assertRaises(ReceiverError):
            self.receive(build_batch("obd", records).payload)

    def test_naive_timestamp(self):

        records = self.document["records"]
        records[0]["observed_at"] = "2026-12-06T12:00:00"

        with self.assertRaises(ReceiverError):
            self.receive(build_batch("obd", records).payload)

    def test_source_mismatch(self):

        with self.assertRaises(ReceiverError):

            self.receiver.receive(
                device="wrangler",
                source="simulator",
                payload=self.batch.payload,
            )

    def test_device_isolation(self):

        self.receive()

        self.receiver.receive(
            device="second-jeep",
            source="obd",
            payload=self.batch.payload,
        )

        self.assertEqual(self.count(), 3)
        self.assertEqual(
            self.receiver.count(device="second-jeep"), 3
        )

    def test_conflicting_record(self):

        self.receive()

        records = copy.deepcopy(self.document["records"])
        records[0]["payload"]["engine_rpm"] = 9999

        with self.assertRaises(ReceiverError):
            self.receive(build_batch("obd", records).payload)

        self.assertEqual(self.count(), 3)

    def test_atomic_rollback(self):

        self.receive()

        conflict = copy.deepcopy(
            self.document["records"][0]
        )

        conflict["payload"]["engine_rpm"] = 9999

        with HistoryStore(self.sender_path) as store:

            store.append_many([new_record("obd")])

        latest = json.loads(
            self.queue.next_batch().payload
        )["records"][-1]

        batch = build_batch(
            "obd", [latest, conflict]
        )

        with self.assertRaises(ReceiverError):
            self.receive(batch.payload)

        self.assertEqual(self.count(), 3)

    def test_private_permissions(self):

        self.assertEqual(
            self.receiver_path.stat().st_mode & 0o777,
            0o600,
        )

    def test_sender_database_rejected(self):

        with self.assertRaises(ReceiverError):
            HistoryReceiver(self.sender_path)

    def test_integrity(self):

        self.receive()

        self.assertEqual(
            self.receiver.integrity_check(), "ok"
        )
