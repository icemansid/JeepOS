"""Regression tests for JeepOS logging configuration."""

import logging
import os
import stat
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from src.logging_config import (
    DEFAULT_LOG_FILE,
    LOG_FILE_ENV,
    MAX_LOG_BYTES,
    LOG_BACKUP_COUNT,
    JeepOSFileHandler,
    resolve_log_file,
    configure_logging,
)


class TestLoggingConfiguration(unittest.TestCase):

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)

        self.log_path = (
            Path(self.directory.name) / "jeepos.log"
        )

        self.root = logging.getLogger()
        self.original_handlers = list(self.root.handlers)
        self.original_level = self.root.level

        for handler in self.original_handlers:
            self.root.removeHandler(handler)

        self.obd = logging.getLogger("obd")
        self.obd_handlers = list(self.obd.handlers)
        self.obd_level = self.obd.level
        self.obd_propagate = self.obd.propagate

        self.addCleanup(self.restore_logging)

        environment = patch.dict(
            os.environ,
            {LOG_FILE_ENV: str(self.log_path)},
        )

        environment.start()
        self.addCleanup(environment.stop)

    def restore_logging(self):
        for handler in list(self.root.handlers):
            self.root.removeHandler(handler)
            handler.close()

        for handler in self.original_handlers:
            self.root.addHandler(handler)

        self.root.setLevel(self.original_level)

        for handler in list(self.obd.handlers):
            self.obd.removeHandler(handler)

        for handler in self.obd_handlers:
            self.obd.addHandler(handler)

        self.obd.setLevel(self.obd_level)
        self.obd.propagate = self.obd_propagate

    def test_default_log_file(self):
        with patch.dict(os.environ):
            os.environ.pop(LOG_FILE_ENV, None)

            self.assertEqual(
                resolve_log_file(),
                Path(DEFAULT_LOG_FILE),
            )

    def test_custom_log_file(self):
        self.assertEqual(
            resolve_log_file(),
            self.log_path,
        )

    def test_empty_log_file_rejected(self):
        for value in ("", " ", "   "):
            with self.subTest(value=value):
                with patch.dict(
                    os.environ,
                    {LOG_FILE_ENV: value},
                ):
                    with self.assertRaises(ValueError):
                        resolve_log_file()

    def test_home_directory_expansion(self):
        with patch.dict(
            os.environ,
            {LOG_FILE_ENV: "~/jeepos.log"},
        ):
            self.assertEqual(
                resolve_log_file(),
                Path.home() / "jeepos.log",
            )

    def test_production_limits(self):
        self.assertEqual(
            MAX_LOG_BYTES,
            5 * 1024 * 1024,
        )

        self.assertEqual(LOG_BACKUP_COUNT, 4)

    def test_log_file_created(self):
        result = configure_logging()

        self.assertEqual(result, self.log_path)
        self.assertTrue(self.log_path.is_file())

    def test_log_message_written(self):
        configure_logging()

        logging.info("JeepOS logging test")

        self.assertIn(
            "INFO root: JeepOS logging test",
            self.log_path.read_text(),
        )

    def test_info_logging_level(self):
        configure_logging()

        logging.debug("Hidden debug message")
        logging.info("Visible information")

        content = self.log_path.read_text()

        self.assertNotIn(
            "Hidden debug message", content
        )

        self.assertIn(
            "Visible information", content
        )

    def test_debug_logging_level(self):
        configure_logging(debug=True)

        logging.debug("Visible debug message")

        self.assertIn(
            "Visible debug message",
            self.log_path.read_text(),
        )

    def test_utf8_logging(self):
        configure_logging()

        logging.info("Temperature: 25°C")

        self.assertIn(
            "Temperature: 25°C",
            self.log_path.read_text(
                encoding="utf-8"
            ),
        )

    def test_handler_configuration(self):
        configure_logging()

        self.assertEqual(
            len(self.root.handlers), 1
        )

        handler = self.root.handlers[0]

        self.assertIsInstance(
            handler, JeepOSFileHandler
        )

        self.assertEqual(
            handler.maxBytes, MAX_LOG_BYTES
        )

        self.assertEqual(
            handler.backupCount, LOG_BACKUP_COUNT
        )

    @unittest.skipUnless(
        os.name == "posix",
        "POSIX file permissions required",
    )
    def test_new_file_permissions(self):
        configure_logging()

        permissions = stat.S_IMODE(
            self.log_path.stat().st_mode
        )

        self.assertEqual(permissions, 0o600)

    def test_existing_log_preserved(self):
        self.log_path.write_text(
            "Previous log entry\n"
        )

        configure_logging()

        logging.info("New log entry")

        content = self.log_path.read_text()

        self.assertIn(
            "Previous log entry", content
        )

        self.assertIn(
            "New log entry", content
        )

    def test_obd_logging_forwarded(self):
        configure_logging()

        self.obd.info("OBD logging test")

        self.assertTrue(self.obd.propagate)

        self.assertEqual(
            self.obd.level, logging.NOTSET
        )

        self.assertIn(
            "OBD logging test",
            self.log_path.read_text(),
        )

    def test_missing_parent_directory(self):
        missing_path = (
            self.log_path.parent
            / "missing"
            / "jeepos.log"
        )

        with patch.dict(
            os.environ,
            {LOG_FILE_ENV: str(missing_path)},
        ):
            with self.assertRaises(OSError):
                configure_logging()

    def test_reconfiguration_no_duplicates(self):
        configure_logging()
        configure_logging()

        logging.info("Unique message")

        self.assertEqual(
            len(self.root.handlers), 1
        )

        self.assertEqual(
            self.log_path.read_text().count(
                "Unique message"
            ),
            1,
        )

    def test_rotation_and_retention(self):
        with patch(
            "src.logging_config.MAX_LOG_BYTES",
            512,
        ):
            configure_logging()

        for index in range(200):
            logging.info(
                "Record %03d %s",
                index,
                "X" * 100,
            )

        files = sorted(
            self.log_path.parent.glob(
                "jeepos.log*"
            )
        )

        self.assertEqual(len(files), 5)

        for index in range(1, 5):
            backup = Path(
                f"{self.log_path}.{index}"
            )

            self.assertTrue(backup.exists())

        self.assertFalse(
            Path(f"{self.log_path}.5").exists()
        )

        for path in files:
            self.assertLessEqual(
                path.stat().st_size, 512
            )

        self.assertIn(
            "Record 199",
            self.log_path.read_text(),
        )

        combined = "".join(
            path.read_text() for path in files
        )

        self.assertNotIn(
            "Record 000", combined
        )

    @unittest.skipUnless(
        os.name == "posix",
        "POSIX file permissions required",
    )
    def test_rotated_file_permissions(self):
        with patch(
            "src.logging_config.MAX_LOG_BYTES",
            512,
        ):
            configure_logging()

        for index in range(100):
            logging.info(
                "%03d %s", index, "X" * 100
            )

        files = list(
            self.log_path.parent.glob(
                "jeepos.log*"
            )
        )

        self.assertGreater(len(files), 1)

        for path in files:
            with self.subTest(path=path.name):
                self.assertEqual(
                    stat.S_IMODE(
                        path.stat().st_mode
                    ),
                    0o600,
                )

    def test_central(self):
        from datetime import datetime, timezone
        configure_logging()
        fmt = self.root.handlers[0].formatter
        r = logging.makeLogRecord({})
        for month, result in [(1, "06:00:00.000 CST"), (7, "07:00:00.000 CDT")]:
            r.created = datetime(2026, month, 1, 12, tzinfo=timezone.utc).timestamp()
            self.assertTrue(fmt.formatTime(r).endswith(result))

    def test_rate_limit(self):
        configure_logging()
        log = logging.getLogger("src.obd.vehicle")
        with patch("src.logging_config.time.monotonic", side_effect=[0, 1, 300]):
            for _ in range(3):
                log.info("Attempting ECU communication recovery")
        data = self.log_path.read_text()
        self.assertEqual(data.count("Attempting ECU"), 2)
        self.assertIn("1 repeats suppressed", data)

    def test_bypass(self):
        for debug in [False, True]:
            configure_logging(debug)
            log = logging.getLogger("obd.obd")
            for _ in range(2):
                log.error("Closing connection")
                log.warning("Unexpected condition")
                log.info("Closing connection")
        data = self.log_path.read_text()
        self.assertEqual(data.count("ERROR obd.obd"), 4)
        self.assertEqual(data.count("Unexpected condition"), 4)
        self.assertEqual(data.count("INFO obd.obd"), 3)

    def test_nul(self):
        self.log_path.write_bytes(b"before\0after")
        configure_logging()
        backup = Path(str(self.log_path) + ".nul.1")
        self.assertEqual(backup.read_bytes(), b"before\0after")
        self.assertEqual(stat.S_IMODE(backup.stat().st_mode), 0o600)
        self.assertNotIn(b"\0", self.log_path.read_bytes())

    def test_slots(self):
        from src.logging_config import quarantine
        for n in (1, 2, 3):
            self.log_path.write_bytes(bytes([0,n]))
            quarantine(self.log_path)
        self.assertEqual(self.log_path.read_bytes(), bytes([0,3]))
        for n in (1,2):
            self.assertEqual(Path(f"{self.log_path}.nul.{n}").read_bytes(), bytes([0,n]))


if __name__ == "__main__":
    unittest.main()
