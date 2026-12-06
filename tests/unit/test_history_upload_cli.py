"""Historical uploader command-line regression tests."""

import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from src.history.store import HistoryStore
from src.history.upload import main, parse_arguments

from test_history_delivery import new_record


class TestUploadCLI(unittest.TestCase):

    def setUp(self):

        directory = tempfile.TemporaryDirectory()

        self.addCleanup(directory.cleanup)

        self.database = (
            Path(directory.name)
            / "history.sqlite3"
        )

        with HistoryStore(self.database) as store:

            store.append_many([
                new_record("simulator")
            ])

        self.arguments = [
            "--source", "simulator",
            "--database", str(self.database),
        ]

    def test_tls_default(self):

        args = parse_arguments(
            self.arguments
            + ["--host", "localhost"]
        )

        self.assertFalse(args.allow_insecure)
        self.assertEqual(args.port, 8883)

    def test_insecure_requires_explicit_option(self):

        args = parse_arguments(
            self.arguments
            + [
                "--host", "localhost",
                "--allow-insecure",
            ]
        )

        self.assertTrue(args.allow_insecure)
        self.assertEqual(args.port, 1883)

    def test_custom_port(self):

        args = parse_arguments(
            self.arguments
            + [
                "--host", "localhost",
                "--port", "2883",
            ]
        )

        self.assertEqual(args.port, 2883)

    def test_status_without_network(self):

        with patch(
            "src.history.upload.MQTTTransport"
        ) as transport:

            result = main(
                self.arguments + ["--status"]
            )

        self.assertEqual(result, 0)
        transport.assert_not_called()

    def test_missing_database_not_created(self):

        missing = self.database.with_name(
            "missing.sqlite3"
        )

        result = main([
            "--source", "simulator",
            "--database", str(missing),
            "--status",
        ])

        self.assertEqual(result, 1)
        self.assertFalse(missing.exists())

    def test_password_prompt(self):

        with (
            patch(
                "src.history.upload.getpass.getpass",
                return_value="test-password",
            ) as password,
            patch(
                "src.history.upload.MQTTTransport"
            ) as transport,
            patch(
                "src.history.upload.upload_pending"
            ) as upload,
        ):

            upload.return_value.batches = 1
            upload.return_value.acknowledged = 1
            upload.return_value.payload_bytes = 100

            result = main(
                self.arguments
                + [
                    "--host", "localhost",
                    "--username", "test-user",
                ]
            )

            self.assertEqual(result, 0)
            password.assert_called_once()

            self.assertEqual(
                transport.call_args.kwargs["password"],
                "test-password",
            )

    def test_network_failure(self):

        with patch(
            "src.history.upload.MQTTTransport",
            side_effect=OSError("Unavailable"),
        ):

            result = main(
                self.arguments
                + ["--host", "localhost"]
            )

        self.assertEqual(result, 1)

        with HistoryStore(self.database) as store:

            self.assertEqual(store.count(), 1)

    def test_invalid_port(self):

        with self.assertRaises(SystemExit):

            parse_arguments(
                self.arguments
                + [
                    "--host", "localhost",
                    "--port", "65536",
                ]
            )

    def test_invalid_batch_limit(self):

        with self.assertRaises(SystemExit):

            parse_arguments(
                self.arguments
                + [
                    "--host", "localhost",
                    "--max-batches", "0",
                ]
            )
