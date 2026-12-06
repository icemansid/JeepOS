"""Scheduled historical upload regression tests."""

import json
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from src.history.delivery import DeliveryQueue
from src.history.mqtt_transport import TransportError

from src.history.scheduled_upload import (
    ConfigurationError,
    load_configuration,
    main,
    run,
)

from src.history.store import HistoryStore

from test_history_delivery import new_record


class TestScheduledUpload(unittest.TestCase):

    def setUp(self):

        directory = tempfile.TemporaryDirectory()

        self.addCleanup(directory.cleanup)

        self.directory = Path(directory.name)

        self.database = (
            self.directory / "history.sqlite3"
        )

        self.config = (
            self.directory / "config.json"
        )

        with HistoryStore(self.database) as store:

            store.append_many([
                new_record("simulator")
            ])

        self.data = {
            "host": "localhost",
            "source": "simulator",
            "database": str(self.database),
            "username": "test-user",
            "password": "test-password",
        }

        self.write_config()

    def write_config(self):

        self.config.write_text(
            json.dumps(self.data)
        )

        self.config.chmod(0o600)

    def test_secure_configuration(self):

        result = load_configuration(self.config)

        self.assertEqual(result["port"], 8883)
        self.assertFalse(result["allow_insecure"])
        self.assertEqual(result["max_batches"], 10)

    def test_insecure_permissions_rejected(self):

        self.config.chmod(0o644)

        with self.assertRaises(ConfigurationError):

            load_configuration(self.config)

    def test_symbolic_link_rejected(self):

        link = self.directory / "link.json"

        link.symlink_to(self.config)

        with self.assertRaises(OSError):

            load_configuration(link)

    def test_missing_password_rejected(self):

        del self.data["password"]
        self.write_config()

        with self.assertRaises(ConfigurationError):

            load_configuration(self.config)

    def test_invalid_source_rejected(self):

        self.data["source"] = "invalid"
        self.write_config()

        with self.assertRaises(ConfigurationError):

            load_configuration(self.config)

    def test_invalid_batch_limit_rejected(self):

        self.data["max_batches"] = 11
        self.write_config()

        with self.assertRaises(ConfigurationError):

            load_configuration(self.config)

    def test_relative_database_rejected(self):

        self.data["database"] = "history.sqlite3"
        self.write_config()

        with self.assertRaises(ConfigurationError):

            load_configuration(self.config)

    def test_explicit_plaintext_configuration(self):

        self.data["allow_insecure"] = True
        self.write_config()

        result = load_configuration(self.config)

        self.assertTrue(result["allow_insecure"])
        self.assertEqual(result["port"], 1883)

    def test_missing_database_no_connection(self):

        self.data["database"] = str(
            self.directory / "missing.sqlite3"
        )

        self.write_config()

        with patch(
            "src.history.scheduled_upload.MQTTTransport"
        ) as transport:

            self.assertEqual(
                run(load_configuration(self.config)),
                0,
            )

            transport.assert_not_called()

    def test_empty_queue_no_connection(self):

        queue = DeliveryQueue(
            self.database,
            source="simulator",
        )

        batch = queue.next_batch()

        queue.acknowledge(
            batch,
            {
                "schema_version": 1,
                "batch_id": batch.batch_id,
                "record_ids": list(batch.record_ids),
                "status": "stored",
            },
        )

        with patch(
            "src.history.scheduled_upload.MQTTTransport"
        ) as transport:

            self.assertEqual(
                run(load_configuration(self.config)),
                0,
            )

            transport.assert_not_called()

    def test_network_failure_retains_data(self):

        with (
            patch(
                "src.history.scheduled_upload.MQTTTransport"
            ),
            patch(
                "src.history.scheduled_upload.upload_pending",
                side_effect=TransportError("Offline"),
            ),
        ):

            result = main([
                "--config", str(self.config)
            ])

        self.assertEqual(result, 75)

        queue = DeliveryQueue(
            self.database,
            source="simulator",
        )

        self.assertEqual(
            queue.statistics()["pending"],
            1,
        )

    def test_successful_scheduled_delivery(self):

        def deliver(queue, transport, *, max_batches):

            batch = queue.next_batch()

            count = queue.acknowledge(
                batch,
                {
                    "schema_version": 1,
                    "batch_id": batch.batch_id,
                    "record_ids": list(batch.record_ids),
                    "status": "stored",
                },
            )

            from src.history.uploader import UploadResult

            return UploadResult(
                1,
                count,
                batch.size,
            )

        with (
            patch(
                "src.history.scheduled_upload.MQTTTransport"
            ) as transport,
            patch(
                "src.history.scheduled_upload.upload_pending",
                side_effect=deliver,
            ),
        ):

            result = run(
                load_configuration(self.config)
            )

        self.assertEqual(result, 0)

        self.assertTrue(
            transport.call_args.kwargs["tls"]
        )

        queue = DeliveryQueue(
            self.database,
            source="simulator",
        )

        self.assertEqual(
            queue.statistics()["pending"],
            0,
        )

        self.assertEqual(
            queue.statistics()["total"],
            1,
        )
