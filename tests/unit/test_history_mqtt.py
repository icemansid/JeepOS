"""Offline MQTT transport and upload session tests."""

import json
import tempfile
import unittest

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from src.history.delivery import (
    DeliveryError,
    DeliveryQueue,
    build_batch,
)

from src.history.mqtt_transport import (
    MQTTTransport,
    TransportError,
    history_topics,
)

from src.history.store import HistoryStore
from src.history.uploader import upload_pending

from test_history_delivery import new_record


class FakeClient:

    def __init__(self):

        self.connected = False
        self.publish_count = 0
        self.closed = False

        self.mode = "success"
        self.last_publication = None

    def tls_set(self):
        pass

    def username_pw_set(self, username, password):
        pass

    def connect_async(self, *args, **kwargs):
        pass

    def loop_start(self):

        if self.mode == "connection_failure":

            self.on_connect_fail(self, None)

        elif self.mode == "connection_rejected":

            self.on_connect(
                self, None, None, 5, None
            )

        else:

            self.connected = True

            self.on_connect(
                self, None, None, 0, None
            )

        return 0

    def subscribe(self, topic, qos):

        self.subscription = topic

        code = (
            128
            if self.mode == "subscription_rejected"
            else 1
        )

        self.on_subscribe(
            self, None, 1, [code], None
        )

        return 0, 1

    def emit(self, payload, *, retain=False):

        self.on_message(
            self,
            None,
            SimpleNamespace(
                topic=self.subscription,
                payload=payload,
                retain=retain,
            ),
        )

    def publish(self, topic, payload, qos, retain):

        self.publish_count += 1

        self.last_publication = (
            topic, payload, qos, retain
        )

        if self.mode == "publish_failure":

            return SimpleNamespace(rc=4)

        if self.mode == "disconnect":

            self.on_disconnect(
                self, None, None, 1, None
            )

            return SimpleNamespace(rc=0)

        document = json.loads(payload)

        acknowledgement = {
            "schema_version": 1,
            "batch_id": document["batch_id"],
            "record_ids": [
                record["record_id"]
                for record in document["records"]
            ],
            "status": "stored",
        }

        if self.mode == "partial":

            acknowledgement["record_ids"].pop()

        elif self.mode == "wrong_batch":

            acknowledgement["batch_id"] = "wrong"

        elif self.mode == "broker_only":

            return SimpleNamespace(rc=0)

        elif self.mode == "malformed":

            self.emit(b"not json")

            return SimpleNamespace(rc=0)

        self.emit(
            json.dumps(
                acknowledgement
            ).encode(),
            retain=self.mode == "retained",
        )

        return SimpleNamespace(rc=0)

    def disconnect(self):

        self.connected = False
        self.closed = True

        self.on_disconnect(
            self, None, None, 0, None
        )

        return 0

    def loop_stop(self):
        return 0


class TestMQTTTransport(unittest.TestCase):

    def setUp(self):

        self.client = FakeClient()

        mqtt = SimpleNamespace(
            Client=MagicMock(
                return_value=self.client
            ),
            CallbackAPIVersion=SimpleNamespace(
                VERSION2=2
            ),
            MQTTv311=4,
        )

        self.transport = MQTTTransport(
            host="localhost",
            source="simulator",
            timeout=0.03,
            mqtt_module=mqtt,
        )

        self.addCleanup(self.transport.close)

        self.batch = build_batch(
            "simulator",
            [
                {
                    "record_id": "test-record",
                    "payload": {"rpm": 750},
                }
            ],
        )

    def exchange(self):

        self.transport.open()

        return self.transport.exchange(
            self.batch
        )

    def test_topic_names(self):

        batch, ack = history_topics(
            "wrangler",
            "obd",
        )

        self.assertEqual(
            batch,
            "jeepos/v1/wrangler/obd/history/batch",
        )

        self.assertEqual(
            ack,
            "jeepos/v1/wrangler/obd/history/ack",
        )

    def test_invalid_device(self):

        for device in ("", "#", "+", "a/b"):

            with self.subTest(device=device):

                with self.assertRaises(ValueError):

                    history_topics(device)

    def test_insecure_transport_requires_opt_in(self):

        with self.assertRaises(ValueError):

            MQTTTransport(
                host="localhost",
                tls=False,
            )

    def test_successful_exchange(self):

        result = self.exchange()

        self.assertEqual(
            result["status"],
            "stored",
        )

        self.assertEqual(
            result["batch_id"],
            self.batch.batch_id,
        )

    def test_qos_and_retention(self):

        self.exchange()

        topic, payload, qos, retain = (
            self.client.last_publication
        )

        self.assertEqual(qos, 1)
        self.assertFalse(retain)

        self.assertEqual(
            payload,
            self.batch.payload,
        )

    def test_connection_failure(self):

        self.client.mode = "connection_failure"

        with self.assertRaises(TransportError):

            self.exchange()

    def test_connection_rejected(self):

        self.client.mode = "connection_rejected"

        with self.assertRaises(TransportError):

            self.exchange()

    def test_subscription_rejected(self):

        self.client.mode = "subscription_rejected"

        with self.assertRaises(TransportError):

            self.exchange()

        self.assertEqual(
            self.client.publish_count,
            0,
        )

    def test_publish_failure(self):

        self.client.mode = "publish_failure"

        with self.assertRaises(TransportError):

            self.exchange()

    def test_missing_storage_ack(self):

        self.client.mode = "broker_only"

        with self.assertRaises(TransportError):

            self.exchange()

    def test_wrong_batch_ignored(self):

        self.client.mode = "wrong_batch"

        with self.assertRaises(TransportError):

            self.exchange()

    def test_retained_ack_ignored(self):

        self.client.mode = "retained"

        with self.assertRaises(TransportError):

            self.exchange()

    def test_malformed_ack_ignored(self):

        self.client.mode = "malformed"

        with self.assertRaises(TransportError):

            self.exchange()

    def test_disconnect_during_exchange(self):

        self.client.mode = "disconnect"

        with self.assertRaises(TransportError):

            self.exchange()

    def test_source_mismatch(self):

        self.transport.open()

        batch = build_batch(
            "obd",
            [{"record_id": "physical-record"}],
        )

        with self.assertRaises(TransportError):

            self.transport.exchange(batch)

    def test_connection_cleanup(self):

        self.exchange()
        self.transport.close()

        self.assertTrue(
            self.client.closed
        )


class TestUploadSession(unittest.TestCase):

    def setUp(self):

        directory = tempfile.TemporaryDirectory()

        self.addCleanup(directory.cleanup)

        self.path = (
            Path(directory.name)
            / "history.sqlite3"
        )

        with HistoryStore(self.path) as store:

            store.append_many([
                new_record()
                for _ in range(5)
            ])

        self.queue = DeliveryQueue(
            self.path,
            max_records=2,
        )

        self.transport = MagicMock()

        self.transport.exchange.side_effect = (
            self.valid_ack
        )

    @staticmethod
    def valid_ack(batch):

        return {
            "schema_version": 1,
            "batch_id": batch.batch_id,
            "record_ids": list(batch.record_ids),
            "status": "stored",
        }

    def test_complete_upload(self):

        result = upload_pending(
            self.queue,
            self.transport,
        )

        self.assertEqual(result.batches, 3)
        self.assertEqual(result.acknowledged, 5)

        self.assertEqual(
            self.queue.statistics()["pending"],
            0,
        )

        self.transport.close.assert_called_once()

    def test_bounded_upload(self):

        result = upload_pending(
            self.queue,
            self.transport,
            max_batches=1,
        )

        self.assertEqual(result.acknowledged, 2)

        self.assertEqual(
            self.queue.statistics()["pending"],
            3,
        )

    def test_network_failure_preserves_records(self):

        self.transport.exchange.side_effect = (
            TransportError("Offline")
        )

        with self.assertRaises(TransportError):

            upload_pending(
                self.queue,
                self.transport,
            )

        self.assertEqual(
            self.queue.statistics()["pending"],
            5,
        )

        self.transport.close.assert_called_once()

    def test_partial_ack_preserves_records(self):

        def partial(batch):

            ack = self.valid_ack(batch)

            ack["record_ids"].pop()

            return ack

        self.transport.exchange.side_effect = partial

        with self.assertRaises(DeliveryError):

            upload_pending(
                self.queue,
                self.transport,
            )

        self.assertEqual(
            self.queue.statistics()["pending"],
            5,
        )

    def test_open_failure_preserves_records(self):

        self.transport.open.side_effect = (
            TransportError("Offline")
        )

        with self.assertRaises(TransportError):

            upload_pending(
                self.queue,
                self.transport,
            )

        self.assertEqual(
            self.queue.statistics()["pending"],
            5,
        )

        self.transport.close.assert_called_once()

    def test_retry_after_failure(self):

        first = self.queue.next_batch()

        self.transport.exchange.side_effect = (
            TransportError("Offline")
        )

        with self.assertRaises(TransportError):

            upload_pending(
                self.queue,
                self.transport,
            )

        self.assertEqual(
            self.queue.next_batch(),
            first,
        )

        self.transport.exchange.side_effect = (
            self.valid_ack
        )

        result = upload_pending(
            self.queue,
            self.transport,
        )

        self.assertEqual(
            result.acknowledged,
            5,
        )

    def test_empty_queue_does_not_connect(self):

        upload_pending(
            self.queue,
            self.transport,
        )

        transport = MagicMock()

        result = upload_pending(
            self.queue,
            transport,
        )

        self.assertEqual(
            result.acknowledged,
            0,
        )

        transport.open.assert_not_called()
